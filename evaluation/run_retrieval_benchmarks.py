import argparse
import csv
import json
import statistics
import time

from pathlib import Path

import httpx


parser = argparse.ArgumentParser()

parser.add_argument(
    "--dataset",
    default="datasets/evaluation/evaluation_dataset.jsonl"
)

parser.add_argument(
    "--embedding-url",
    default="http://localhost:8002"
)

parser.add_argument(
    "--retrieval-url",
    default="http://localhost:8003"
)

parser.add_argument(
    "--output-dir",
    default="docs/experiments/evaluation"
)

args = parser.parse_args()


dataset_path = Path(args.dataset)
output_dir = Path(args.output_dir)

output_dir.mkdir(
    parents=True,
    exist_ok=True
)

dataset = [
    json.loads(line)
    for line in dataset_path.read_text(
        encoding="utf-8"
    ).splitlines()
    if line.strip()
]

if len(dataset) != 50:
    raise SystemExit(
        f"Expected 50 questions, found {len(dataset)}"
    )


# Seven configurations.
# E1-E5: advanced retrieval variations.
# E6: dense baseline.
# E7: advanced retrieval without neighbors.

experiments = [
    {
        "id": "E1",
        "mode": "advanced",
        "top_k": 5,
        "candidate_k": 20,
        "max_contexts": 8,
        "neighbors": True
    },
    {
        "id": "E2",
        "mode": "advanced",
        "top_k": 3,
        "candidate_k": 20,
        "max_contexts": 8,
        "neighbors": True
    },
    {
        "id": "E3",
        "mode": "advanced",
        "top_k": 10,
        "candidate_k": 20,
        "max_contexts": 10,
        "neighbors": True
    },
    {
        "id": "E4",
        "mode": "advanced",
        "top_k": 5,
        "candidate_k": 10,
        "max_contexts": 8,
        "neighbors": True
    },
    {
        "id": "E5",
        "mode": "advanced",
        "top_k": 5,
        "candidate_k": 40,
        "max_contexts": 8,
        "neighbors": True
    },
    {
        "id": "E6",
        "mode": "dense",
        "top_k": 5,
        "candidate_k": 5,
        "max_contexts": 5,
        "neighbors": False
    },
    {
        "id": "E7",
        "mode": "advanced",
        "top_k": 5,
        "candidate_k": 20,
        "max_contexts": 5,
        "neighbors": False
    }
]


def expected_references(item):

    return {
        (
            ref["document_id"],
            ref["page"]
        )
        for ref in item.get(
            "source_references", []
        )
    }


def chunk_references(chunk):

    document_id = chunk.get("document_id")

    pages = chunk.get("source_pages")

    if not pages:
        page = chunk.get("page")
        pages = [page] if page is not None else []

    return {
        (document_id, page)
        for page in pages
        if document_id is not None
    }


def calculate_metrics(chunks, expected, top_k):

    ranked = chunks[:top_k]

    returned_refs = set()

    relevant_ranks = []

    relevant_chunks = 0

    for rank, chunk in enumerate(ranked, start=1):

        refs = chunk_references(chunk)

        returned_refs.update(refs)

        if refs.intersection(expected):

            relevant_ranks.append(rank)
            relevant_chunks += 1

    first_rank = (
        relevant_ranks[0]
        if relevant_ranks else None
    )

    return {
        "hit_rate": int(first_rank is not None),

        "mrr": (
            1 / first_rank
            if first_rank else 0
        ),

        "precision": (
            relevant_chunks / top_k
        ),

        "page_reference_recall": (
            len(returned_refs.intersection(expected))
            / len(expected)
            if expected else None
        )
    }


def embed_questions(client):

    embeddings = {}

    print("\nGenerating question embeddings...")

    for index, item in enumerate(dataset, start=1):

        question_id = item["question_id"]

        response = client.post(
            f"{args.embedding_url}/embed",
            json={
                "texts": [item["question"]],
                "input_type": "query"
            }
        )

        response.raise_for_status()

        data = response.json()

        vector = data["embeddings"][0]

        if len(vector) != 384:
            raise ValueError(
                f"{question_id}: expected 384 dimensions"
            )

        embeddings[question_id] = vector

        print(
            f"Embedding {index}/{len(dataset)}: {question_id}"
        )

    return embeddings


all_results = []
experiment_summaries = []


with httpx.Client(timeout=180) as client:

    embeddings = embed_questions(client)

    for experiment in experiments:

        exp_id = experiment["id"]

        print("\n" + "=" * 55)
        print(f"Running {exp_id}: {experiment}")
        print("=" * 55)

        results = []

        for index, item in enumerate(dataset, start=1):

            question_id = item["question_id"]

            payload = {
                "vector": embeddings[question_id],
                "top_k": experiment["top_k"]
            }

            if experiment["mode"] == "advanced":

                payload.update({
                    "question": item["question"],
                    "candidate_k": experiment["candidate_k"],
                    "expand_neighbors": experiment["neighbors"],
                    "max_contexts": experiment["max_contexts"]
                })

            started = time.perf_counter()

            try:

                response = client.post(
                    f"{args.retrieval_url}/retrieve",
                    json=payload
                )

                response.raise_for_status()

                data = response.json()

                elapsed_ms = (
                    time.perf_counter() - started
                ) * 1000

                chunks = data.get("chunks", [])

                # The API may return primary results
                # followed by expanded neighbor contexts.
                # Only primary results are ranked metrics.

                primary_count = data.get(
                    "primary_count",
                    experiment["top_k"]
                )

                primary_chunks = chunks[:primary_count]

                expected = expected_references(item)

                metrics = None

                if item["answerable"]:

                    metrics = calculate_metrics(
                        primary_chunks,
                        expected,
                        experiment["top_k"]
                    )

                result = {
                    "experiment": exp_id,
                    "question_id": question_id,
                    "category": item["category"],
                    "answerable": item["answerable"],
                    "status": "success",
                    "metrics": metrics,
                    "primary_count": len(primary_chunks),
                    "expanded_count": max(
                        0,
                        len(chunks) - len(primary_chunks)
                    ),
                    "retrieval_latency_ms": data.get(
                        "latency_ms",
                        elapsed_ms
                    ),
                    "total_request_latency_ms": elapsed_ms,
                    "retrieval_mode": data.get(
                        "retrieval_mode",
                        experiment["mode"]
                    ),
                    "routed_documents": data.get(
                        "routed_documents",
                        []
                    ),
                    "chunks": chunks
                }

            except Exception as error:

                result = {
                    "experiment": exp_id,
                    "question_id": question_id,
                    "category": item["category"],
                    "answerable": item["answerable"],
                    "status": "error",
                    "error": str(error),
                    "metrics": None
                }

            results.append(result)

            print(
                f"{index}/{len(dataset)} "
                f"{question_id}: {result['status']}",
                flush=True
            )

        successful = [
            r for r in results
            if r["status"] == "success"
        ]

        answerable_total = sum(
            1 for item in dataset
            if item["answerable"]
        )

        answerable_results = [
            r for r in results
            if r["answerable"]
        ]

        def average_metric(name):

            values = [
                r["metrics"][name]
                for r in answerable_results
                if r["status"] == "success"
                and r["metrics"] is not None
                and r["metrics"].get(name) is not None
            ]

            # Failed answerable queries count as zero.
            return (
                sum(values) / answerable_total
                if answerable_total else 0
            )

        latencies = [
            r["retrieval_latency_ms"]
            for r in successful
            if r.get("retrieval_latency_ms") is not None
        ]

        summary = {
            **experiment,
            "total_questions": len(dataset),
            "successful_requests": len(successful),
            "failed_requests": len(dataset) - len(successful),
            "answerable_questions": answerable_total,
            "hit_rate_at_k": average_metric("hit_rate"),
            "mrr_at_k": average_metric("mrr"),
            "precision_at_k": average_metric("precision"),
            "page_reference_recall": average_metric(
                "page_reference_recall"
            ),
            "average_retrieval_latency_ms": (
                statistics.mean(latencies)
                if latencies else None
            )
        }

        experiment_summaries.append(summary)

        experiment_file = output_dir / f"{exp_id}_results.json"

        experiment_file.write_text(
            json.dumps(
                {
                    "experiment": experiment,
                    "summary": summary,
                    "results": results
                },
                indent=2,
                ensure_ascii=False
            ),
            encoding="utf-8"
        )

        all_results.extend(results)

        print("\nExperiment summary:")
        print(json.dumps(summary, indent=2))


# Save combined JSON.

combined = {
    "dataset": str(dataset_path),
    "question_count": len(dataset),
    "experiments": experiment_summaries,
    "results": all_results
}

(output_dir / "all_experiments.json").write_text(
    json.dumps(
        combined,
        indent=2,
        ensure_ascii=False
    ),
    encoding="utf-8"
)


# Save comparison CSV.

csv_path = output_dir / "retrieval_comparison.csv"

with csv_path.open(
    "w",
    newline="",
    encoding="utf-8"
) as file:

    writer = csv.DictWriter(
        file,
        fieldnames=list(experiment_summaries[0].keys())
    )

    writer.writeheader()
    writer.writerows(experiment_summaries)


# Save per-question CSV.

detail_path = output_dir / "retrieval_question_results.csv"

with detail_path.open(
    "w",
    newline="",
    encoding="utf-8"
) as file:

    fields = [
        "experiment",
        "question_id",
        "category",
        "answerable",
        "status",
        "hit_rate",
        "mrr",
        "precision",
        "page_reference_recall",
        "retrieval_latency_ms",
        "expanded_count",
        "error"
    ]

    writer = csv.DictWriter(
        file,
        fieldnames=fields
    )

    writer.writeheader()

    for result in all_results:

        metrics = result.get("metrics") or {}

        writer.writerow({
            "experiment": result["experiment"],
            "question_id": result["question_id"],
            "category": result["category"],
            "answerable": result["answerable"],
            "status": result["status"],
            "hit_rate": metrics.get("hit_rate"),
            "mrr": metrics.get("mrr"),
            "precision": metrics.get("precision"),
            "page_reference_recall": metrics.get(
                "page_reference_recall"
            ),
            "retrieval_latency_ms": result.get(
                "retrieval_latency_ms"
            ),
            "expanded_count": result.get("expanded_count"),
            "error": result.get("error", "")
        })


# Save Markdown report.

report = [
    "# InsureRAG Retrieval Evaluation",
    "",
    f"Dataset: `{dataset_path}`",
    "",
    f"Total questions: {len(dataset)}",
    "",
    "Metrics are calculated using manually specified "
    "document/page references. They are not semantic "
    "chunk relevance judgments.",
    "",
    "Expanded neighboring contexts are excluded from "
    "primary ranking metrics.",
    "",
    "| Experiment | Mode | Top K | Candidates | Hit Rate | MRR | Precision | Page Recall | Avg Latency (ms) | Failures |",
    "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"
]

for s in experiment_summaries:

    def fmt(value):
        return (
            f"{value:.4f}"
            if isinstance(value, (int, float))
            else "N/A"
        )

    report.append(
        f"| {s['id']} "
        f"| {s['mode']} "
        f"| {s['top_k']} "
        f"| {s['candidate_k']} "
        f"| {fmt(s['hit_rate_at_k'])} "
        f"| {fmt(s['mrr_at_k'])} "
        f"| {fmt(s['precision_at_k'])} "
        f"| {fmt(s['page_reference_recall'])} "
        f"| {fmt(s['average_retrieval_latency_ms'])} "
        f"| {s['failed_requests']} |"
    )

report.extend([
    "",
    "## Interpretation",
    "",
    "- Hit Rate@K measures whether at least one expected page reference appears in the primary results.",
    "- MRR@K measures the reciprocal rank of the first matching page reference.",
    "- Precision@K measures the fraction of primary result chunks matching an expected page reference.",
    "- Page-reference Recall measures the proportion of expected document/page pairs retrieved.",
    "- Latency is measured per retrieval request.",
    "- Unanswerable and irrelevant questions are retained in the results but excluded from reference-ranking metrics.",
    "- This retrieval benchmark does not measure generation faithfulness, answer correctness, or abstention accuracy.",
    "",
    "## Experiment configurations",
    ""
])

for s in experiment_summaries:

    report.append(
        f"- **{s['id']}**: {s['mode']}, top_k={s['top_k']}, "
        f"candidate_k={s['candidate_k']}, "
        f"neighbors={s['neighbors']}, "
        f"max_contexts={s['max_contexts']}."
    )

(output_dir / "retrieval_evaluation_report.md").write_text(
    "\n".join(report) + "\n",
    encoding="utf-8"
)


print("\n==========================================")
print("ALL RETRIEVAL EXPERIMENTS FINISHED")
print("==========================================")

print("Comparison:", csv_path)
print("Per-question results:", detail_path)
print("Combined results:", output_dir / "all_experiments.json")
print("Report:", output_dir / "retrieval_evaluation_report.md")
