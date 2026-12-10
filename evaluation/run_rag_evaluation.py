"""Evaluate the running InsureRAG system on the 50-question dataset.

Three steps, each resumable (finished questions are cached and skipped):

    uv run python evaluation/run_rag_evaluation.py collect   # real API answers
    uv run python evaluation/run_rag_evaluation.py judge     # LLM judgments
    uv run python evaluation/run_rag_evaluation.py report    # tables and CSV

`collect` needs the stack in real mode (PIPELINE_MODE=real, LLM_MODE=real).
Delete answers.jsonl and judgments.jsonl to start a fresh run.
"""

import argparse
import csv
import hashlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv()

import judge as judging
from rag_metrics import abstention_report, mean, ratio

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "datasets/evaluation/evaluation_dataset.jsonl"
OUTPUT = ROOT / "docs/experiments/rag_evaluation"
GATEWAY = os.getenv("GATEWAY_URL", "http://localhost:8000")
GENERATOR_TPM = int(os.getenv("GENERATOR_TPM", "8000"))
METRICS = (
    "answer_relevancy",
    "faithfulness",
    "context_precision",
    "context_recall",
    "answer_correctness",
)


def read_jsonl(path):
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x]


def append(path, record):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record, ensure_ascii=False) + "\n")


def collect():
    done = {r["question_id"] for r in read_jsonl(OUTPUT / "answers.jsonl")}
    questions = [q for q in read_jsonl(DATASET) if q["question_id"] not in done]
    print(f"{len(done)} collected, {len(questions)} to go")
    with httpx.Client(base_url=GATEWAY, timeout=200) as client:
        for item in questions:
            failures = []
            for _ in range(5):
                response = client.post("/api/v1/query", json={
                    "question": item["question"], "include_contexts": True,
                })
                if response.status_code == 200:
                    break
                failures.append(response.status_code)
                # 503 here is normally the LLM's per-minute limit.
                judging.time.sleep(30)
            if response.status_code != 200:
                print(item["question_id"], "failed", failures, flush=True)
                continue
            data = response.json()
            if data["simulated"]:
                sys.exit("The system is in mock mode; results would be meaningless.")
            append(OUTPUT / "answers.jsonl", {
                "question_id": item["question_id"], "failed_attempts": failures,
                **{k: data[k] for k in (
                    "answer", "abstained", "citations", "contexts",
                    "latency_ms", "usage", "request_id",
                )},
            })
            used = sum(data["usage"].values()) or 2500
            print(item["question_id"], "abstained" if data["abstained"] else "answered",
                  f"{data['latency_ms']:.0f}ms {used}tok", flush=True)
            judging.pace(used, GENERATOR_TPM)


def judge_all():
    answers = {r["question_id"]: r for r in read_jsonl(OUTPUT / "answers.jsonl")}
    done = {r["question_id"] for r in read_jsonl(OUTPUT / "judgments.jsonl")}
    with httpx.Client(timeout=200) as client:
        for item in read_jsonl(DATASET):
            qid = item["question_id"]
            answer = answers.get(qid)
            # Only answered, answerable questions have claims to grade.
            if (qid in done or not answer or not item["answerable"]
                    or answer["abstained"]):
                continue
            try:
                result = judging.judge(
                    client, item["question"], item["reference_answer"],
                    answer["answer"], answer["contexts"],
                )
            except judging.QuotaExhaustedError as error:
                sys.exit(f"Judge quota exhausted; rerun later. {error}")
            append(OUTPUT / "judgments.jsonl", {
                "question_id": qid, "judge_model": judging.MODEL, **result,
            })
            print(qid, {k: round(v, 2) for k, v in result["metrics"].items()
                        if v is not None}, flush=True)
            judging.pace(result["judge_tokens"])


def build_records():
    answers = {r["question_id"]: r for r in read_jsonl(OUTPUT / "answers.jsonl")}
    judgments = {r["question_id"]: r for r in read_jsonl(OUTPUT / "judgments.jsonl")}
    records = []
    for item in read_jsonl(DATASET):
        qid = item["question_id"]
        answer = answers.get(qid)
        record = {
            "question_id": qid,
            "category": item["category"],
            "answerable": item["answerable"],
            "question": item["question"],
            "reference_answer": item["reference_answer"],
            "expected_references": [
                f"{r['document_id']}:{r['page']}" for r in item["source_references"]
            ],
            "status": "not_collected",
            **dict.fromkeys(METRICS),
        }
        if answer:
            retrieved = [f"{c['document_id']}:{c['page']}" for c in answer["contexts"]]
            record.update(
                generated_answer=answer["answer"],
                abstained=answer["abstained"],
                retrieved_contexts=answer["contexts"],
                retrieved_document_ids=sorted(
                    {c["document_id"] for c in answer["contexts"]}
                ),
                citations=[
                    f"{c['document_id']}:{c['page']}" for c in answer["citations"]
                ],
                latency_ms=answer["latency_ms"],
                page_recall=ratio(
                    ref in retrieved for ref in record["expected_references"]
                ),
            )
            if not item["answerable"]:
                record["status"] = (
                    "correct_abstention" if answer["abstained"]
                    else "unsupported_answer"
                )
            elif answer["abstained"]:
                # An answerable question left unanswered earns nothing for it.
                record.update(status="false_abstention",
                              answer_relevancy=0.0, answer_correctness=0.0)
            elif qid in judgments:
                record.update(status="judged", **judgments[qid]["metrics"])
            else:
                record["status"] = "not_judged"
        records.append(record)
    return records


def table(rows, header):
    lines = [f"| {header} | n | " + " | ".join(METRICS) + " | latency ms |",
             "|---|---:|" + "---:|" * (len(METRICS) + 1)]
    for name, group in rows:
        cells = [mean(r[m] for r in group) for m in METRICS]
        cells.append(mean(r.get("latency_ms") for r in group))
        lines.append(f"| {name} | {len(group)} | " + " | ".join(
            "–" if c is None else (f"{c:.0f}" if c > 1 else f"{c:.3f}") for c in cells
        ) + " |")
    return "\n".join(lines)


def report():
    records = build_records()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    collected = [r for r in records if r["status"] != "not_collected"]
    latencies = sorted(r["latency_ms"] for r in collected)
    answerable = [r for r in records if r["answerable"]
                  and r["status"] in ("judged", "false_abstention")]
    abstention = abstention_report(collected)
    categories = list(dict.fromkeys(r["category"] for r in records))
    counts = {}
    for r in records:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
        capture_output=True, text=True, check=False,
    ).stdout.strip()
    config = {
        "generated_at": datetime.now(UTC).isoformat(),
        "base_commit": commit,
        "dataset": str(DATASET.relative_to(ROOT)),
        "dataset_sha256": hashlib.sha256(DATASET.read_bytes()).hexdigest(),
        "generator_model": os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
        "judge_model": judging.MODEL,
        "embedding_model": "BAAI/bge-small-en-v1.5",
        "retrieval": {"mode": "advanced", "top_k": 5, "chunk_size": 256,
                      "chunk_overlap": 26},
        "status_counts": counts,
    }
    summary = {
        "config": config,
        "overall": {m: mean(r[m] for r in answerable) for m in METRICS},
        "abstention": abstention,
        "page_recall": mean(r.get("page_recall") for r in collected
                            if r["answerable"]),
        "latency_ms": {
            "mean": mean(latencies),
            "p50": latencies[len(latencies) // 2] if latencies else None,
            "p95": latencies[int(0.95 * (len(latencies) - 1))] if latencies else None,
        },
    }
    (OUTPUT / "config.json").write_text(json.dumps(config, indent=2) + "\n")
    (OUTPUT / "results.json").write_text(json.dumps(
        {"summary": summary, "records": records}, indent=2, ensure_ascii=False) + "\n")

    fields = ["question_id", "category", "answerable", "status", "abstained",
              *METRICS, "page_recall", "latency_ms", "expected_references",
              "citations", "question", "reference_answer", "generated_answer"]
    with (OUTPUT / "results.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fields, extrasaction="ignore",
                                lineterminator="\n")
        writer.writeheader()
        for r in records:
            writer.writerow({
                k: " ".join(r[k]) if isinstance(r.get(k), list) else r.get(k)
                for k in fields
            })

    by_category = [
        (c, [r for r in answerable if r["category"] == c]) for c in categories
    ]
    problems = [r for r in records if r["status"] in (
        "false_abstention", "unsupported_answer", "not_judged", "not_collected"
    ) or (r["status"] == "judged" and (r["answer_correctness"] < 0.6
                                       or (r["faithfulness"] or 0) < 0.8))]
    lines = [
        "# RAG evaluation summary",
        "",
        (f"Generated {config['generated_at']} · generator `{config['generator_model']}`"
        f" · judge `{judging.MODEL}`"),
        "",
        ("Method and how to reproduce: [README.md](README.md). Causes of failures: "
        "[error_analysis.md](error_analysis.md)."),
        "",
        "## Coverage of this run",
        "",
        "| Status | Questions |",
        "|---|---:|",
        *[f"| {k} | {v} |" for k, v in sorted(counts.items())],
        "",
        "## Overall (answerable questions)",
        "",
        table([("all answerable", answerable)], "scope"),
        "",
        "## By category",
        "",
        table([g for g in by_category if g[1]], "category"),
        "",
        "## Abstention (scored separately)",
        "",
        "| Measure | Value |",
        "|---|---:|",
        *[f"| {k} | {v:.3f} |" if isinstance(v, float) else f"| {k} | {v} |"
          for k, v in abstention.items()],
        "",
        (f"Page recall of retrieved contexts: {summary['page_recall']:.3f}. "
        f"Latency p50 {summary['latency_ms']['p50']:.0f} ms, "
        f"p95 {summary['latency_ms']['p95']:.0f} ms."),
        "",
        "## Error analysis",
        "",
        ("Questions with a wrong abstention decision, correctness below 0.6 or "
        "faithfulness below 0.8:"),
        "",
        "| ID | Category | Status | Correctness | Faithfulness | Page recall |",
        "|---|---|---|---:|---:|---:|",
        *[
            f"| {r['question_id']} | {r['category']} | {r['status']} | "
            + " | ".join("–" if r.get(k) is None else f"{r[k]:.2f}" for k in (
                "answer_correctness", "faithfulness", "page_recall"))
            + " |"
            for r in problems
        ],
        "",
    ]
    (OUTPUT / "summary.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:40]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("step", choices=["collect", "judge", "report"])
    {"collect": collect, "judge": judge_all, "report": report}[
        parser.parse_args().step
    ]()
