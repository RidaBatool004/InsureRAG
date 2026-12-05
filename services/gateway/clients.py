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
    request_id: str
) -> list[dict]:

    response = await client.post(
        settings.retrieval_url + "/retrieve",
        json={
            "vector": vector,
            "top_k": settings.top_k
        },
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
