import httpx

from .config import settings


def _headers(request_id: str) -> dict[str, str]:
    return {"X-Request-ID": request_id}


async def embed_query(
    client: httpx.AsyncClient,
    question: str,
    request_id: str
) -> list[float]:

    response = await client.post(
        settings.query_embedding_url + "/embed",
        json={
            "texts": [question],
            "input_type": "query"
        },
        headers=_headers(request_id)
    )

    response.raise_for_status()

    return response.json()["embeddings"][0]


async def retrieve_contexts(
    client: httpx.AsyncClient,
    vector: list[float],
    request_id: str,
    question: str | None = None
) -> list[dict]:

    # With the question, retrieval runs its advanced pipeline (routing,
    # reranking, neighbour expansion). Without it, dense search only.
    payload = {
        "vector": vector,
        "top_k": settings.top_k
    }

    if question:
        payload["question"] = question

    response = await client.post(
        settings.retrieval_url + "/retrieve",
        json=payload,
        headers=_headers(request_id)
    )

    response.raise_for_status()

    return response.json()["chunks"]


async def generate_response(
    client: httpx.AsyncClient,
    question: str,
    contexts: list[dict],
    request_id: str
) -> dict:

    response = await client.post(
        settings.generation_url + "/generate",
        json={
            "question": question,
            "contexts": contexts
        },
        headers=_headers(request_id)
    )

    response.raise_for_status()

    return response.json()


async def ingest_document(
    client: httpx.AsyncClient,
    filename: str,
    content: bytes,
    allow_review: bool,
    request_id: str
) -> dict:

    response = await client.post(
        settings.ingestion_url + "/ingest",
        files={
            "file": (filename, content, "application/pdf")
        },
        data={
            "allow_review": str(allow_review).lower()
        },
        headers=_headers(request_id),
        timeout=settings.ingestion_timeout_seconds
    )

    response.raise_for_status()

    return response.json()
