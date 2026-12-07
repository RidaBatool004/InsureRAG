import json
from pathlib import Path
from time import perf_counter

import numpy as np
import torch
from sentence_transformers import SentenceTransformer


MODEL_NAME = "BAAI/bge-small-en-v1.5"

QUERY_PREFIX = (
    "Represent this sentence for searching "
    "relevant passages: "
)

OUTPUT_DIR = Path("docs/experiments")


def main():

    torch.set_num_threads(2)

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    print("Loading embedding model...", flush=True)

    start = perf_counter()

    model = SentenceTransformer(
        MODEL_NAME,
        device="cpu"
    )

    loading_time = perf_counter() - start

    print("Model loaded successfully.")

    dimensions = (
        model.get_sentence_embedding_dimension()
    )

    max_length = model.max_seq_length

    print("Model:", MODEL_NAME)
    print("Dimensions:", dimensions)
    print("Maximum sequence length:", max_length)

    documents = [
        "Motor insurance protects insured vehicles.",

        "Travel insurance covers certain risks "
        "during a journey.",

        "Home insurance protects residential property.",

        "Bananas are a type of fruit."
    ]

    print("\nGenerating document embeddings...")

    start = perf_counter()

    vectors = model.encode(
        documents,
        batch_size=4,
        normalize_embeddings=True
    )

    embedding_time = perf_counter() - start

    print("Embedding shape:", vectors.shape)

    assert vectors.shape == (4, 384)

    assert np.isfinite(vectors).all()

    assert np.allclose(
        np.linalg.norm(vectors, axis=1),
        1.0,
        atol=1e-5
    )

    query = "Which insurance protects my car?"

    start = perf_counter()

    query_vector = model.encode(
        QUERY_PREFIX + query,
        normalize_embeddings=True
    )

    query_time = perf_counter() - start

    scores = np.dot(
        vectors,
        query_vector
    )

    rankings = sorted(
        zip(documents, scores),
        key=lambda item: item[1],
        reverse=True
    )

    print("\nQuery:", query)

    print("\nSimilarity results:")

    for document, score in rankings:

        print(f"{score:.4f} | {document}")

    assert rankings[0][0] == documents[0]

    results = {
        "model": MODEL_NAME,
        "device": "cpu",
        "dimensions": dimensions,
        "maximum_sequence_length": max_length,
        "model_loading_seconds": loading_time,
        "document_embedding_seconds": embedding_time,
        "query_embedding_seconds": query_time,
        "document_count": len(documents),
        "query": query,
        "rankings": [
            {
                "text": document,
                "similarity": float(score)
            }
            for document, score in rankings
        ],
        "test_passed": True
    }

    output_path = (
        OUTPUT_DIR / "embedding_smoke_test.json"
    )

    output_path.write_text(
        json.dumps(results, indent=2),
        encoding="utf-8"
    )

    print("\nModel loading time:",
          round(loading_time, 3), "seconds")

    print("Document embedding time:",
          round(embedding_time, 3), "seconds")

    print("Query embedding time:",
          round(query_time, 3), "seconds")

    print("\nResults saved to:", output_path)

    print("Embedding model test passed.")


if __name__ == "__main__":
    main()