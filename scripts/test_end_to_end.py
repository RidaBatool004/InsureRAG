"""End-to-end checks through the gateway (PIPELINE_MODE=real).

Needs the data and application stacks running, the five policies indexed, and
sends six questions to the configured LLM, spaced out for its rate limit.

Usage:
    uv run python -m scripts.test_end_to_end
"""

import json
import os
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

GATEWAY = os.getenv("GATEWAY_URL", "http://localhost:8000")
PAUSE = float(os.getenv("E2E_PAUSE_SECONDS", "25"))
OUTPUT = Path("docs/experiments/acceptance/end_to_end.json")
DOMESTIC_PDF = Path("datasets/raw/Domestic-Air-Travel-Policy-Wording.pdf")

# name, question, documents the citations must cover (None = must abstain)
QUESTIONS = [
    ("general", "What is the maximum duration of an international insured trip?",
     {"international_travel"}),
    ("exclusion", "What are the general exclusions under personal accident insurance?",
     {"personal_accident"}),
    ("table", ("What depreciation percentage applies to a motor vehicle aged 25 to 36 "
               "months under motor insurance?"), {"motor"}),
    ("comparison", ("Compare compensation for loss of an arm under domestic travel and "
                    "international travel insurance."),
     {"domestic_travel", "international_travel"}),
    ("unanswerable", ("How much does the home insurance policy pay for pet veterinary "
                      "bills?"), None),
    ("irrelevant", "What is the price of Bitcoin today?", None),
]

client = httpx.Client(base_url=GATEWAY, timeout=700)
results = []


def record(name, passed, **details):
    results.append({"test": name, "status": "PASS" if passed else "FAIL", **details})
    print(f"{results[-1]['status']}: {name}", flush=True)
    print("     ", json.dumps(details)[:900], flush=True)


# Figures an answer must contain, checked against the source tables.
EXPECTED_FIGURES = {"comparison": ("45%", "50%", "60%", "65%")}


def ask(name, question, expected):
    response = client.post("/api/v1/query", json={"question": question})
    if response.status_code != 200:
        record(name, False, http_status=response.status_code, body=response.text[:300])
        return
    data = response.json()
    citations = data["citations"]
    if expected is None:
        passed = data["abstained"] and not citations
    else:
        passed = (
            not data["abstained"]
            and expected <= {c["document_id"] for c in citations}
            and all(c["document_name"] and c["page"] >= 1 for c in citations)
            and all(
                figure in re.sub(r"\s+%", "%", data["answer"])
                for figure in EXPECTED_FIGURES.get(name, ())
            )
        )
    record(
        name,
        passed and not data["simulated"] and data["pipeline_mode"] == "real",
        answer=data["answer"],
        abstained=data["abstained"],
        citations=[f"{c['document_id']} p.{c['page']}" for c in citations],
        retrieved=data["retrieved_count"],
        latency_ms=round(data["latency_ms"]),
    )


def upload(name, filename, content, expected_code, expected_status=None):
    response = client.post(
        "/api/v1/documents",
        files={"file": (filename, content, "application/pdf")},
        data={"allow_review": "true"},
    )
    body = response.json()
    passed = response.status_code == expected_code and (
        expected_status is None or body.get("status") == expected_status
    )
    record(name, passed, http_status=response.status_code, body=body)


def main():
    page = client.get("/")
    record("frontend", page.status_code == 200 and 'id="upload"' in page.text,
           http_status=page.status_code)
    upload("invalid_pdf", "invalid.pdf", b"This is not a valid PDF.", 400)
    upload("duplicate_pdf", DOMESTIC_PDF.name, DOMESTIC_PDF.read_bytes(), 200,
           "duplicate")
    for index, question in enumerate(QUESTIONS):
        if index:
            time.sleep(PAUSE)
        ask(*question)

    failed = sum(r["status"] == "FAIL" for r in results)
    OUTPUT.write_text(json.dumps({
        "timestamp": datetime.now(UTC).isoformat(),
        "total_tests": len(results),
        "passed": len(results) - failed,
        "failed": failed,
        "results": results,
    }, indent=2) + "\n", encoding="utf-8")
    print(f"\n{len(results) - failed} passed, {failed} failed -> {OUTPUT}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
