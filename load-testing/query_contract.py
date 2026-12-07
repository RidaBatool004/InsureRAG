"""Request and response contract for POST /api/v1/query.

Kept free of Locust imports so that unit tests and the benchmark runner can
use it without Locust's gevent monkey-patching.
"""

QUERY_PATH = "/api/v1/query"

# Prefix added by the Generation service when LLM_MODE=mock
# (services/generation/llm.py). The Gateway's `simulated` flag cannot be used
# to tell the LLM modes apart: it is always true when PIPELINE_MODE=mock.
SIMULATED_PREFIX = "[SIMULATED RESPONSE]"

REQUIRED_FIELDS = {
    "request_id",
    "question",
    "answer",
    "abstained",
    "citations",
    "latency_ms",
    "retrieved_count",
    "simulated",
    "pipeline_mode",
}

# A question the mock retriever can answer; used by the runner's preflight.
PREFLIGHT_QUESTION = (
    "What coverage is provided under the domestic air travel insurance policy?"
)

QUESTIONS = [
    PREFLIGHT_QUESTION,
    "What risks does motor insurance cover?",
    "Does motor insurance cover flooding?",
    "What does travel insurance cover?",
    "Does travel insurance cover medical expenses?",
    "What are the exclusions for pre-existing conditions in health insurance?",
    "How soon must a hospitalization claim be notified?",
    # Off-topic on purpose: the system should abstain with HTTP 200.
    "What is the price of Bitcoin today?",
]


def build_payload(question: str) -> dict[str, str]:
    return {"question": question}


def validate_response(
    status_code: int,
    body: object,
    expected_llm_mode: str | None = None,
) -> str | None:
    """Return a failure message, or None if the response is acceptable.

    `body` is the decoded JSON, or None if it could not be decoded. An
    abstention is a correct RAG outcome, not a failure.
    """
    if status_code != 200:
        return f"HTTP {status_code}"
    if not isinstance(body, dict):
        return "Invalid JSON response"

    missing = REQUIRED_FIELDS - body.keys()
    if missing:
        return f"Invalid response schema: missing {', '.join(sorted(missing))}"
    if not isinstance(body["abstained"], bool):
        return "Invalid response schema: abstained is not a boolean"
    if not isinstance(body["answer"], str):
        return "Invalid response schema: answer is not a string"
    if not isinstance(body["citations"], list):
        return "Invalid response schema: citations is not a list"

    if body["abstained"] or expected_llm_mode is None:
        return None

    simulated = body["answer"].startswith(SIMULATED_PREFIX)
    if expected_llm_mode == "mock" and not simulated:
        return "LLM mode mismatch: expected mock, got a non-simulated answer"
    if expected_llm_mode == "real" and simulated:
        return "LLM mode mismatch: expected real, got a simulated answer"
    return None
