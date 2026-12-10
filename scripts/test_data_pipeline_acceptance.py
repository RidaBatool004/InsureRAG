import hashlib
import json
import os
from pathlib import Path
from time import perf_counter
from datetime import datetime, timezone

import httpx

from dotenv import load_dotenv
from qdrant_client import QdrantClient, models


load_dotenv()

COLLECTION = os.getenv(
    "QDRANT_COLLECTION",
    "insurance_policies_v1"
)

QDRANT_URL = os.getenv(
    "QDRANT_URL",
    "http://localhost:6333"
)

INGESTION_URL = os.getenv(
    "INGESTION_URL",
    "http://localhost:8001"
)

EMBEDDING_URL = os.getenv(
    "QUERY_EMBEDDING_URL",
    "http://localhost:8002"
)

RETRIEVAL_URL = os.getenv(
    "RETRIEVAL_URL",
    "http://localhost:8003"
)

MANIFEST = Path("datasets/manifest.json")

OUTPUT = Path(
    "docs/experiments/acceptance/"
    "data_pipeline_acceptance.json"
)

results = []


def run_test(name, function):

    start = perf_counter()

    try:

        details = function()

        result = {
            "test": name,
            "status": "PASS",
            "details": details
        }

    except Exception as error:

        result = {
            "test": name,
            "status": "FAIL",
            "error": str(error)
        }

    result["duration_ms"] = round(
        (perf_counter() - start) * 1000,
        3
    )

    results.append(result)

    print(
        f"{result['status']}: {name}",
        flush=True
    )

    if result["status"] == "FAIL":
        print(result["error"])


db = QdrantClient(
    url=QDRANT_URL,
    timeout=30
)

client = httpx.Client(timeout=900)

manifest = json.loads(
    MANIFEST.read_text()
)


def count_points():

    return db.count(
        collection_name=COLLECTION,
        exact=True
    ).count


def dataset_integrity():

    assert len(manifest["documents"]) == 5

    pages = 0

    for doc in manifest["documents"]:

        path = Path("datasets/raw") / doc["filename"]

        digest = hashlib.sha256(
            path.read_bytes()
        ).hexdigest()

        assert digest == doc["sha256"], (
            f"Hash mismatch: {path.name}"
        )

        pages += doc["page_count"]

    assert pages == 62

    return {
        "documents": 5,
        "pages": pages
    }


def document_coverage():

    counts = {}

    for doc in manifest["documents"]:

        docid = doc["document_id"]

        count = db.count(
            collection_name=COLLECTION,
            count_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="document_id",
                        match=models.MatchValue(
                            value=docid
                        )
                    )
                ]
            ),
            exact=True
        ).count

        assert count > 0, docid

        counts[docid] = count

    return counts


def table_coverage():

    count = db.count(
        collection_name=COLLECTION,
        count_filter=models.Filter(
            must=[
                models.FieldCondition(
                    key="content_type",
                    match=models.MatchValue(
                        value="table_row"
                    )
                )
            ]
        ),
        exact=True
    ).count

    assert count == 121, (
        f"Expected 121 table rows, got {count}"
    )

    return {"table_chunks": count}


def health_checks():

    statuses = {}

    for name, url in [
        ("embedding", EMBEDDING_URL),
        ("ingestion", INGESTION_URL),
        ("retrieval", RETRIEVAL_URL)
    ]:

        response = client.get(
            url + "/health/ready"
        )

        response.raise_for_status()

        statuses[name] = response.json()

    return statuses


def duplicate_ingestion():

    before = count_points()

    doc = next(
        item for item in manifest["documents"]
        if item["document_id"] == "domestic_travel"
    )

    path = Path("datasets/raw") / doc["filename"]

    with path.open("rb") as file:

        response = client.post(
            INGESTION_URL + "/ingest",

            files={
                "file": (
                    path.name,
                    file,
                    "application/pdf"
                )
            },

            data={
                "document_id": doc["document_id"],
                "source_url": doc.get(
                    "source_page", ""
                ),
                "allow_review": "true"
            }
        )

    response.raise_for_status()

    result = response.json()

    after = count_points()

    assert result["status"] == "duplicate"
    assert result["chunks_indexed"] == 0
    assert before == after

    return {
        "points_before": before,
        "points_after": after,
        "ingestion_response": result
    }


def invalid_pdf():

    before = count_points()

    response = client.post(
        INGESTION_URL + "/ingest",

        files={
            "file": (
                "invalid.pdf",
                b"This is not a valid PDF.",
                "application/pdf"
            )
        }
    )

    assert response.status_code == 400, (
        response.text
    )

    live = client.get(
        INGESTION_URL + "/health/live"
    )

    assert live.status_code == 200

    assert count_points() == before

    return {
        "invalid_upload_status": response.status_code,
        "service_alive": True,
        "points_unchanged": True
    }


def retrieval():

    question = (
        "What depreciation percentage applies "
        "to a motor vehicle aged 25 to 36 months?"
    )

    embedding = client.post(
        EMBEDDING_URL + "/embed",

        json={
            "texts": [question],
            "input_type": "query"
        }
    )

    embedding.raise_for_status()

    vector = embedding.json()["embeddings"][0]

    assert len(vector) == 384

    response = client.post(
        RETRIEVAL_URL + "/retrieve",

        json={
            "question": question,
            "vector": vector,
            "top_k": 5,
            "candidate_k": 20,
            "max_contexts": 8
        }
    )

    response.raise_for_status()

    result = response.json()

    assert result["retrieval_mode"] == "advanced"

    chunks = result["chunks"]

    assert chunks

    relevant = [
        chunk for chunk in chunks

        if chunk["document_id"] == "motor"
        and chunk["page"] == 3
        and "30%" in chunk["text"]
        and "25-36" in chunk["text"]
    ]

    assert relevant, (
        "Expected depreciation record missing"
    )

    return {
        "retrieval_mode": result["retrieval_mode"],
        "contexts": len(chunks),
        "retrieval_latency_ms": result["latency_ms"]
    }


def metrics():

    statuses = {}

    for name, url in [
        ("embedding", EMBEDDING_URL),
        ("ingestion", INGESTION_URL),
        ("retrieval", RETRIEVAL_URL)
    ]:

        response = client.get(
            url + "/metrics"
        )

        response.raise_for_status()

        assert "rag_" in response.text

        statuses[name] = "metrics exposed"

    return statuses


tests = [
    ("Dataset integrity", dataset_integrity),
    ("Document coverage", document_coverage),
    ("Structured table coverage", table_coverage),
    ("Service readiness", health_checks),
    ("Duplicate document prevention", duplicate_ingestion),
    ("Invalid PDF handling", invalid_pdf),
    ("Advanced retrieval API", retrieval),
    ("Prometheus metrics", metrics)
]


try:

    for name, function in tests:
        run_test(name, function)

finally:

    client.close()
    db.close()


summary = {
    "timestamp": datetime.now(
        timezone.utc
    ).isoformat(),

    "total_tests": len(results),

    "passed": sum(
        r["status"] == "PASS"
        for r in results
    ),

    "failed": sum(
        r["status"] == "FAIL"
        for r in results
    ),

    "results": results
}


OUTPUT.parent.mkdir(
    parents=True,
    exist_ok=True
)

OUTPUT.write_text(
    json.dumps(summary, indent=2),
    encoding="utf-8"
)

print("\nFINAL ACCEPTANCE RESULTS")

print(json.dumps(summary, indent=2))

if summary["failed"]:
    raise SystemExit(1)