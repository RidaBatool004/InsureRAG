import pytest

from services.generation import llm

from services.generation.schemas import (
    GenerationRequest,
    RetrievedChunk
)


@pytest.mark.asyncio
async def test_empty_context_abstention():

    request = GenerationRequest(
        question="What is covered?",
        contexts=[]
    )

    result = await llm.generate_answer(
        request,
        client=None
    )

    assert result.abstained is True

    assert result.cited_chunk_ids == []

    assert result.input_tokens == 0


@pytest.mark.asyncio
async def test_mock_generation(
    monkeypatch
):

    monkeypatch.setattr(
        llm.settings,
        "llm_mode",
        "mock"
    )

    request = GenerationRequest(

        question="What is covered?",

        contexts=[
            RetrievedChunk(
                chunk_id="test-001",
                document_id="test",
                document_name="Synthetic Policy",
                page=1,
                text="Synthetic test coverage."
            )
        ]
    )

    result = await llm.generate_answer(
        request,
        client=None
    )

    assert result.simulated is True

    assert result.abstained is False

    assert result.cited_chunk_ids == [
        "test-001"
    ]