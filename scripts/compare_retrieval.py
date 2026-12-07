import argparse
import json
from time import perf_counter

import httpx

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


with httpx.Client(timeout=120) as client:

    embedding = client.post(
        "http://localhost:8002/embed",
        json={
            "texts": [args.question],
            "input_type": "query"
        }
    )

    embedding.raise_for_status()

    vector = embedding.json()[
        "embeddings"
    ][0]

    response = client.post(
        "http://localhost:8003/retrieve",
        json={
            "vector": vector,
            "top_k": args.candidate_k
        }
    )

    response.raise_for_status()

    candidates = response.json()["chunks"]


print("\nQUESTION:", args.question)

print("\nCandidates:", len(candidates))


def display(title, chunks):

    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)

    for rank, chunk in enumerate(
        chunks,
        start=1
    ):

        print(f"\nRank: {rank}")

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
            "Dense score:",
            chunk["score"]
        )

        if "rerank_score" in chunk:

            print(
                "Lexical score:",
                round(chunk["lexical_score"], 4)
            )

            print(
                "Numeric score:",
                round(chunk["numeric_score"], 4)
            )

            print(
                "Phrase score:",
                round(chunk["phrase_score"], 4)
            )

            print(
                "Rerank score:",
                round(chunk["rerank_score"], 4)
            )

        print("\nText:\n")

        print(chunk["text"])


display(
    "BASELINE DENSE RETRIEVAL",
    candidates[:args.top_k]
)

start = perf_counter()

ranked = rerank(
    args.question,
    candidates,
    top_k=args.top_k
)

elapsed = (
    perf_counter() - start
) * 1000

display(
    "RERANKED RETRIEVAL",
    ranked
)

print(
    "\nReranking latency:",
    round(elapsed, 3),
    "ms"
)