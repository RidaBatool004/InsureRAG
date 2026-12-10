import argparse
from time import perf_counter

import httpx

from qdrant_client import QdrantClient

from services.retrieval.document_router import (
    detect_documents
)

from services.retrieval.query_expansion import (
    expand_query
)

from services.retrieval.reranker import rerank

from services.retrieval.candidate_search import (
    search_candidates,
    select_balanced_results
)

from services.retrieval.context_expander import (
    expand_contexts
)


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

parser.add_argument(
    "--max-contexts",
    type=int,
    default=8
)

parser.add_argument(
    "--no-neighbors",
    action="store_true"
)

args = parser.parse_args()

COLLECTION = "insurance_policies_v1"

total_start = perf_counter()


# 1. Document routing
document_ids = detect_documents(
    args.question
)

print("\nQuestion:", args.question)

print("Detected policies:", document_ids)

print(
    "Expanded lexical query:",
    expand_query(args.question)
)


# 2. Query embedding
start = perf_counter()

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

embedding_ms = (
    perf_counter() - start
) * 1000


# 3. Candidate retrieval
client = QdrantClient(
    url="http://localhost:6333",
    timeout=15
)

start = perf_counter()

candidates = search_candidates(
    client=client,
    collection=COLLECTION,
    vector=vector,
    document_ids=document_ids,
    candidate_k=args.candidate_k
)

search_ms = (
    perf_counter() - start
) * 1000

print("\nCandidate count:", len(candidates))


# 4. Reranking
start = perf_counter()

ranked = rerank(
    args.question,
    candidates,
    top_k=len(candidates)
)

ranked = select_balanced_results(
    ranked_candidates=ranked,
    document_ids=document_ids,
    top_k=args.top_k
)

rerank_ms = (
    perf_counter() - start
) * 1000


# 5. Context expansion
start = perf_counter()

if args.no_neighbors:

    contexts = ranked

else:

    contexts = expand_contexts(
        client=client,
        collection=COLLECTION,
        ranked_chunks=ranked,
        window=1,
        max_contexts=args.max_contexts
    )

expansion_ms = (
    perf_counter() - start
) * 1000


# 6. Display results
for rank, chunk in enumerate(
    contexts,
    start=1
):

    print("\n" + "=" * 70)

    print("Context:", rank)

    print(
        "Retrieval reason:",
        chunk.get(
            "retrieval_reason",
            "primary"
        )
    )

    print(
        "Document:",
        chunk["document_name"]
    )

    print("Page:", chunk["page"])

    print(
        "Section:",
        chunk.get("section")
    )

    print(
        "Chunk index:",
        chunk.get("chunk_index")
    )

    print(
        "Dense score:",
        chunk.get("score")
    )

    print(
        "Rerank score:",
        chunk.get("rerank_score")
    )

    print(
        "Requires review:",
        chunk.get("requires_review")
    )

    print("\nText:\n")

    print(chunk["text"])


client.close()


# 7. Performance summary
print("\n" + "=" * 70)

print("PERFORMANCE SUMMARY")

print("=" * 70)

print(f"Embedding: {embedding_ms:.3f} ms")

print(f"Qdrant search: {search_ms:.3f} ms")

print(f"Reranking: {rerank_ms:.3f} ms")

print(
    f"Context expansion: "
    f"{expansion_ms:.3f} ms"
)

print(
    f"Total pipeline: "
    f"{(perf_counter() - total_start) * 1000:.3f} ms"
)

print("Primary contexts:", len(ranked))

print("Final contexts:", len(contexts))