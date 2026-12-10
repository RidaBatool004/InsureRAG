"""Locust user for the InsureRAG Gateway.

Manual use:
    uv run --group benchmark locust -f load-testing/locustfile.py \
        --host http://localhost:8000

Optional environment variables (scripts/run_benchmarks.py sets them):
    BENCHMARK_EXPECTED_LLM_MODE  mock | real; fail answers from the other mode
    BENCHMARK_MIN_WAIT           seconds between requests, default 1
    BENCHMARK_MAX_WAIT           seconds between requests, default 3
    BENCHMARK_NEW_CONNECTIONS    "1" closes the connection after each request
    BENCHMARK_QUESTIONS_FILE     JSONL of questions to send instead
"""

import json
import os
import random
from pathlib import Path

from locust import HttpUser, between, task
from query_contract import QUERY_PATH, QUESTIONS, build_payload, validate_response

EXPECTED_LLM_MODE = os.getenv("BENCHMARK_EXPECTED_LLM_MODE") or None
MIN_WAIT = float(os.getenv("BENCHMARK_MIN_WAIT", "1"))
MAX_WAIT = float(os.getenv("BENCHMARK_MAX_WAIT", "3"))
NEW_CONNECTIONS = os.getenv("BENCHMARK_NEW_CONNECTIONS") == "1"

# A JSONL file with a "question" field replaces the built-in questions, which
# are written for the mock retriever.
QUESTIONS_FILE = os.getenv("BENCHMARK_QUESTIONS_FILE")
if QUESTIONS_FILE:
    QUESTIONS = [
        json.loads(line)["question"]
        for line in Path(QUESTIONS_FILE).read_text().splitlines()
        if line.strip()
    ]

# Slightly above the Gateway's UPSTREAM_TIMEOUT_SECONDS (120).
REQUEST_TIMEOUT_SECONDS = 130


class InsuranceUser(HttpUser):

    host = "http://localhost:8000"  # --host overrides this
    wait_time = between(MIN_WAIT, MAX_WAIT)

    @task
    def ask_question(self):
        # Kubernetes Services balance per TCP connection, so a kept-alive
        # connection would pin each user to one Gateway pod.
        headers = {"Connection": "close"} if NEW_CONNECTIONS else {}

        with self.client.post(
            QUERY_PATH,
            json=build_payload(random.choice(QUESTIONS)),
            headers=headers,
            name=QUERY_PATH,
            timeout=REQUEST_TIMEOUT_SECONDS,
            catch_response=True,
        ) as response:
            try:
                body = response.json()
            except ValueError:
                body = None

            error = validate_response(
                response.status_code, body, EXPECTED_LLM_MODE
            )
            if error:
                response.failure(error)
            else:
                response.success()
