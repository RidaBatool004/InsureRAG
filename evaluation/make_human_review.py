"""Build the sheet a person fills in to review the 50 evaluation answers.

    uv run python evaluation/make_human_review.py

Writes docs/experiments/rag_evaluation/human_review.csv. The AI judge's scores
are left out on purpose, so they cannot steer the reviewer. A sheet that
already holds any rating or comment is never overwritten.
"""

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "datasets/evaluation/evaluation_dataset.jsonl"
RESULTS = ROOT / "docs/experiments/rag_evaluation"
SHEET = RESULTS / "human_review.csv"

# Filled in by the reviewer.
REVIEW_COLUMNS = (
    "reference_answer_ok (yes/no)",
    "correctness (1-5)",
    "faithfulness (1-5)",
    "relevancy (1-5)",
    "reviewer_comments",
    "reviewer_name",
    "review_date",
)
CELL_LIMIT = 32000  # spreadsheet programs cut cells at 32,767 characters


def read_jsonl(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line]


def clean(text):
    return " ".join(text.split())


def row(question, answer):
    contexts = answer.get("contexts", [])
    return {
        "question_id": question["question_id"],
        "category": question["category"],
        "answerable": "yes" if question["answerable"] else "no",
        "question": question["question"],
        "reference_answer": question["reference_answer"],
        "generated_answer": answer.get("answer", "NOT COLLECTED"),
        "system_abstained": {True: "yes", False: "no"}.get(
            answer.get("abstained"), ""),
        "citations": "\n".join(
            f"{c['document_name']} p.{c['page']}"
            for c in answer.get("citations", [])),
        "retrieved_evidence": "\n\n".join(
            f"[{number}] {c['document_name']} p.{c['page']}: {clean(c['text'])}"
            for number, c in enumerate(contexts, 1))[:CELL_LIMIT],
        "review_status": "PENDING HUMAN REVIEW",
        **{column: "" for column in REVIEW_COLUMNS},
    }


def main():
    if SHEET.exists():
        with SHEET.open(newline="", encoding="utf-8-sig") as file:
            if any(r.get(column) for r in csv.DictReader(file)
                   for column in REVIEW_COLUMNS):
                sys.exit(f"{SHEET.name} already has review entries; not overwritten.")
    answers = {r["question_id"]: r for r in read_jsonl(RESULTS / "answers.jsonl")}
    rows = [row(q, answers.get(q["question_id"], {})) for q in read_jsonl(DATASET)]
    with SHEET.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]),
                                lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    missing = [r["question_id"] for r in rows
               if r["generated_answer"] == "NOT COLLECTED"]
    print(f"{len(rows)} rows written to {SHEET}; without an answer: {missing or 'none'}")


if __name__ == "__main__":
    main()
