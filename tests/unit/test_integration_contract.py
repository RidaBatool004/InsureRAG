"""Contracts between the gateway and the data and generation services.

No service, model or database needs to be running.
"""

import hashlib
import json
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from services.gateway import main as gateway
from services.gateway.clients import retrieve_contexts as gateway_retrieve
from services.gateway.schemas import QueryRequest
from services.generation.schemas import GenerationRequest
from services.retrieval import engine
from services.retrieval.schemas import Query

VECTOR = [1.0] + [0.0] * 383


async def sent_to_retrieval(**kwargs):
    sent = {}

    def handler(request):
        sent.update(json.loads(request.content))
        return httpx.Response(200, json={"chunks": []})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        await gateway_retrieve(client, VECTOR, "rid", **kwargs)
    return sent


async def test_gateway_request_selects_advanced_retrieval():
    sent = await sent_to_retrieval(question="Motor insurance exclusions?")
    assert Query(**sent).question == "Motor insurance exclusions?"


async def test_gateway_request_without_question_stays_dense():
    assert "question" not in await sent_to_retrieval()


def test_retrieval_chunks_are_accepted_by_generation(monkeypatch):
    primary = {
        "chunk_id": "a", "document_id": "motor", "document_name": "Motor.pdf",
        "page": 3, "section": "Depreciation", "text": "30%", "score": 0.8,
        "source_url": "",
    }
    neighbor = {**primary, "chunk_id": "b", "score": None}
    monkeypatch.setattr(engine, "search_candidates", Mock(return_value=[primary]))
    monkeypatch.setattr(
        engine, "expand_contexts", Mock(return_value=[primary, neighbor])
    )
    body = Query(vector=VECTOR, question="motor insurance depreciation")
    chunks = engine.retrieve_contexts(Mock(), "c", body)["chunks"]

    request = GenerationRequest(question="q", contexts=chunks)

    assert [c.page for c in request.contexts] == [3, 3]
    assert request.contexts[1].score is None


def upload(monkeypatch, handler, mode="real"):
    monkeypatch.setattr(gateway.settings, "pipeline_mode", mode)
    with TestClient(gateway.app) as client:
        gateway.app.state.http_client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler)
        )
        return client.post(
            "/api/v1/documents",
            files={"file": ("policy.pdf", b"%PDF-1.7", "application/pdf")},
        )


def test_upload_returns_ingestion_result(monkeypatch):
    def handler(request):
        assert request.url.path == "/ingest"
        assert request.headers["X-Request-ID"]
        assert b'name="allow_review"\r\n\r\nfalse' in request.content
        return httpx.Response(
            200, json={"document_id": "motor", "status": "duplicate"}
        )

    response = upload(monkeypatch, handler)

    assert response.status_code == 200
    assert response.json()["status"] == "duplicate"
    assert response.json()["request_id"] == response.headers["X-Request-ID"]


@pytest.mark.parametrize(
    ("upstream", "expected"), [(400, 400), (422, 422), (429, 429), (500, 502)]
)
def test_upload_errors(monkeypatch, upstream, expected):
    def handler(request):
        return httpx.Response(upstream, json={"detail": "Invalid PDF"})

    assert upload(monkeypatch, handler).status_code == expected


def test_upload_is_refused_in_mock_mode(monkeypatch):
    def handler(request):
        raise AssertionError("ingestion must not be called")

    assert upload(monkeypatch, handler, mode="mock").status_code == 503


def test_corpus_pdf_keeps_manifest_identity():
    ingestion = pytest.importorskip("services.ingestion.main")
    manifest = json.loads(ingestion.MANIFEST.read_text())
    motor = next(d for d in manifest["documents"] if d["document_id"] == "motor")

    assert ingestion.manifest_entry(motor["sha256"]) == motor
    assert ingestion.manifest_entry(hashlib.sha256(b"x").hexdigest()) is None


@pytest.mark.parametrize("include", [True, False])
def test_contexts_are_returned_only_on_request(monkeypatch, include):
    monkeypatch.setattr(gateway.settings, "pipeline_mode", "mock")

    def handler(request):
        return httpx.Response(200, json={
            "answer": "a", "cited_chunk_ids": ["synthetic-motor-p4-c1"],
            "abstained": False, "input_tokens": 7, "output_tokens": 3,
        })

    with TestClient(gateway.app) as client:
        gateway.app.state.http_client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler)
        )
        body = client.post("/api/v1/query", json={
            "question": "motor cover?", "include_contexts": include,
        }).json()

    if include:
        assert body["contexts"][0]["page"] == 4
        assert body["usage"] == {"input_tokens": 7, "output_tokens": 3}
    else:
        assert body["contexts"] is None and body["usage"] is None


def test_blank_question_is_rejected_at_the_gateway():
    with pytest.raises(ValidationError):
        QueryRequest(question="   ")
    assert QueryRequest(question="  hi  ").question == "hi"
