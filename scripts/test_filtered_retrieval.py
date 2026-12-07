import argparse

import httpx

from qdrant_client import QdrantClient, models

from services.retrieval.document_router import (
    detect_documents
)

from services.retrieval.reranker import rerank


parser = argparse.ArgumentParser()

parser.add_argument("question")

parser.add_argument(
    "--top-k",
    type=int,
    default=5
)

parser.add_argument(
    "--candidate-k",
    type=int,
    default=20
)

args = parser.parse_args()


document_ids = detect_documents(args.question)

print("Question:", args.question)

print("Detected documents:", document_ids)


response = httpx.post(
    "http://localhost:8002/embed",

    json={
        "texts": [args.question],
        "input_type": "query"
    },

    timeout=120
)

response.raise_for_status()

vector = response.json()["embeddings"][0]


client = QdrantClient(
    url="http://localhost:6333"
)


query_filter = None

if document_ids:

    query_filter = models.Filter(
        must=[
            models.FieldCondition(
                key="document_id",

                match=models.MatchAny(
                    any=document_ids
                )
            )
        ]
    )


result = client.query_points(

    collection_name="insurance_policies_v1",

    query=vector,

    query_filter=query_filter,

    limit=args.candidate_k,

    with_payload=True,

    with_vectors=False
)


candidates = []

for point in result.points:

    candidates.append({
        **point.payload,

        "chunk_id": str(point.id),

        "score": float(point.score)
    })


ranked = rerank(
    args.question,
    candidates,
    top_k=args.top_k
)


for rank, chunk in enumerate(ranked, start=1):

    print("\n" + "=" * 60)

    print("Rank:", rank)

    print("Document:", chunk["document_name"])

    print("Page:", chunk["page"])

    print("Dense score:", chunk["score"])

    print("Rerank score:", chunk["rerank_score"])

    print("\nText:\n")

    print(chunk["text"])


client.close()