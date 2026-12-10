"""Failure and edge-case tests against the running Compose deployment.

Services are stopped or reconfigured and then restored. No volume is touched,
and nothing is written to the production Qdrant collection: the duplicate
upload test uses its own temporary collection.

    uv run python scripts/run_reliability_tests.py            # everything
    uv run python scripts/run_reliability_tests.py qdrant_down

Writes docs/experiments/reliability/.
"""

import argparse
import json
import os
import statistics
import subprocess
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/experiments/reliability"
GATEWAY = "http://localhost:8000"
BALANCER = "http://localhost:8080"
QDRANT = "http://localhost:6333"
PROMETHEUS = "http://localhost:9090"
COLLECTION = "insurance_policies_v1"
TEMP_COLLECTION = "reliability_tmp"
SCALE_FILES = [
    "-f", "docker-compose.application.yml", "-f", "docker-compose.data.yml",
    "-f", "docker-compose.monitoring.yml", "-f", "docker-compose.scale.yml",
]
QUESTION = "What is the maximum insured age for domestic travel?"


def docker(*args, env=None):
    result = subprocess.run(
        ["docker", *args], cwd=ROOT, env={**os.environ, **(env or {})},
        capture_output=True, text=True, check=False,
    )
    if result.returncode:
        raise RuntimeError(f"docker {' '.join(args)}: {result.stderr[-600:]}")
    return result.stdout


def points(collection=COLLECTION):
    response = httpx.post(f"{QDRANT}/collections/{collection}/points/count",
                          json={"exact": True}, timeout=10)
    return response.json()["result"]["count"]


def wait_for(url, timeout=240):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if httpx.get(url, timeout=5).status_code == 200:
                return True
        except httpx.HTTPError:
            pass
        time.sleep(2)
    return False


def ask(question=QUESTION, base=GATEWAY, timeout=120):
    """One query, reduced to what a client would see."""
    start = time.perf_counter()
    try:
        response = httpx.post(f"{base}/api/v1/query",
                              json={"question": question}, timeout=timeout)
        body = response.json()
        status = response.status_code
    except (httpx.HTTPError, ValueError) as error:
        status, body = None, {"client_error": type(error).__name__}
    return status, body, (time.perf_counter() - start) * 1000


def brief(status, body):
    keep = ("detail", "answer", "abstained", "citations", "simulated")
    result = {k: body[k] for k in keep if k in body}
    if "citations" in result:
        result["citations"] = len(result["citations"])
    if "answer" in result:
        result["answer"] = result["answer"][:160]
    return {"status": status, **result}


def check(name, expected, actual, passed):
    return {"check": name, "expected": expected, "actual": actual,
            "passed": bool(passed)}


def controlled(status, body, codes):
    """An error the client can act on: an expected code and no internals."""
    text = json.dumps(body)
    return status in codes and "Traceback" not in text and "File \\" not in text


# ----------------------------------------------------------------- scenarios

def input_validation():
    cases = {
        "empty question": {"question": ""},
        "question of only spaces": {"question": "   "},
        "question over 2000 characters": {"question": "a" * 2001},
        "missing question": {},
    }
    results = []
    for name, body in cases.items():
        response = httpx.post(f"{GATEWAY}/api/v1/query", json=body, timeout=30)
        results.append(check(name, "HTTP 422", f"HTTP {response.status_code}",
                             response.status_code == 422))
    return results


def abstains(question, name):
    status, body, _ = ask(question)
    return [check(name, "HTTP 200, abstained, no citations", brief(status, body),
                  status == 200 and body.get("abstained")
                  and not body.get("citations"))]


def irrelevant_question():
    return abstains("What is the capital of France?", "unrelated question")


def missing_context():
    return abstains("What is the annual premium for pet insurance for a dog?",
                    "topic absent from the corpus")


def upload(base, filename, content):
    response = httpx.post(
        f"{base}/api/v1/documents" if base == GATEWAY else f"{base}/ingest",
        files={"file": (filename, content, "application/pdf")},
        data={"allow_review": "true"}, timeout=600)
    return response.status_code, response.json()


def invalid_pdf():
    before = points()
    cases = {
        "plain text named .pdf": ("notes.pdf", b"this is not a pdf"),
        "PDF header followed by garbage": ("broken.pdf", b"%PDF-1.7\n" + b"x" * 4096),
        "wrong file extension": ("notes.txt", b"hello"),
    }
    results = []
    for name, (filename, content) in cases.items():
        status, body = upload(GATEWAY, filename, content)
        results.append(check(name, "HTTP 400 or 422 with a message",
                             {"status": status, **body},
                             controlled(status, body, (400, 422))))
    after = points()
    results.append(check("production collection unchanged", before, after,
                         before == after))
    return results


def duplicate_pdf():
    """Upload one policy twice to a second ingestion instance."""
    before = points()
    name = "insurerag-reliability-ingestion"
    base = "http://localhost:8099"
    pdf = ROOT / "datasets/raw/Motor-Insurance-Policy-Wording.pdf"
    docker("compose", "run", "-d", "--rm", "--no-deps", "--name", name,
           "-e", f"QDRANT_COLLECTION={TEMP_COLLECTION}",
           "-p", "127.0.0.1:8099:8000", "ingestion")
    try:
        if not wait_for(f"{base}/health/ready"):
            raise RuntimeError("temporary ingestion service did not start")
        first = upload(base, pdf.name, pdf.read_bytes())
        count_first = points(TEMP_COLLECTION)
        second = upload(base, "renamed-copy.pdf", pdf.read_bytes())
        count_second = points(TEMP_COLLECTION)
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, check=False)
        httpx.delete(f"{QDRANT}/collections/{TEMP_COLLECTION}", timeout=30)
    return [
        check("first upload is indexed", "status indexed",
              {"status": first[0], **first[1]},
              first[1].get("status") == "indexed"),
        check("same PDF under another name", "status duplicate, 0 chunks",
              {"status": second[0], **second[1]},
              second[1].get("status") == "duplicate"
              and second[1].get("chunks_indexed") == 0),
        check("no extra vectors", count_first, count_second,
              count_first == count_second),
        check("production collection unchanged", before, points(),
              before == points()),
    ]


def alert_state(job):
    data = httpx.get(f"{PROMETHEUS}/api/v1/alerts", timeout=10).json()
    states = [a["state"] for a in data["data"]["alerts"]
              if a["labels"]["alertname"] == "ServiceUnavailable"
              and a["labels"].get("job") == job]
    return states[0] if states else "inactive"


def retrieved_chunks():
    """Embed the question and search, without calling the LLM."""
    vector = httpx.post("http://localhost:8005/embed", json={
        "texts": [QUESTION], "input_type": "query"}, timeout=60)
    response = httpx.post("http://localhost:8003/retrieve", json={
        "vector": vector.json()["embeddings"][0], "question": QUESTION},
        timeout=60)
    return {"status": response.status_code,
            "chunks": len(response.json().get("chunks", []))}


def qdrant_down():
    before = points()
    results = []
    docker("compose", "stop", "qdrant")
    try:
        status, body, ms = ask()
        results.append(check("query while Qdrant is down",
                             "HTTP 502/503/504 with a short message",
                             {**brief(status, body), "ms": round(ms)},
                             controlled(status, body, (502, 503, 504))))
        ready = httpx.get("http://localhost:8003/health/ready", timeout=15)
        results.append(check("retrieval readiness", "HTTP 503",
                             f"HTTP {ready.status_code}", ready.status_code == 503))
        # The rule needs the target to be down for two minutes.
        end = time.time() + 200
        while alert_state("qdrant") != "firing" and time.time() < end:
            time.sleep(10)
        state = alert_state("qdrant")
        results.append(check("ServiceUnavailable alert for qdrant", "firing",
                             state, state == "firing"))
    finally:
        docker("compose", "start", "qdrant")
    recovered = wait_for("http://localhost:8003/health/ready")
    found = retrieved_chunks()
    results.append(check("retrieval after restart", "HTTP 200 with chunks",
                         found, recovered and found["chunks"] > 0))
    results.append(check("index survived the restart", before, points(),
                         before == points()))
    return results


def llm_unavailable():
    results = []
    try:
        docker("compose", "up", "-d", "--no-deps", "--no-build", "generation",
               env={"GROQ_API_KEY": "invalid-key-for-reliability-test",
                    "LLM_MODE": "real"})
        wait_for("http://localhost:8004/health/ready")
        status, body, ms = ask()
        results.append(check("LLM provider rejects the request",
                             "HTTP 502/503 with a short message",
                             {**brief(status, body), "ms": round(ms)},
                             controlled(status, body, (502, 503, 504))))
        docker("compose", "stop", "generation")
        status, body, ms = ask()
        results.append(check("generation service stopped",
                             "HTTP 502/503 with a short message",
                             {**brief(status, body), "ms": round(ms)},
                             controlled(status, body, (502, 503, 504))))
    finally:
        docker("compose", "up", "-d", "--no-deps", "--no-build", "generation")
    ready = wait_for("http://localhost:8004/health/ready")
    results.append(check("generation ready after restore", True, ready, ready))
    return results


def high_concurrency():
    """100 simultaneous requests. The LLM is simulated to protect the quota."""
    try:
        docker("compose", "up", "-d", "--no-deps", "--no-build", "generation",
               env={"LLM_MODE": "mock"})
        wait_for("http://localhost:8004/health/ready")
        with ThreadPoolExecutor(100) as pool:
            replies = list(pool.map(lambda _: ask(timeout=180), range(100)))
        codes = Counter(str(status) for status, _, _ in replies)
        times = sorted(ms for _, _, ms in replies)
        healthy = httpx.get(f"{GATEWAY}/health/ready", timeout=30).status_code
    finally:
        docker("compose", "up", "-d", "--no-deps", "--no-build", "generation")
    wait_for("http://localhost:8004/health/ready")
    summary = {"status_codes": dict(codes),
               "median_ms": round(statistics.median(times)),
               "max_ms": round(times[-1])}
    return [
        check("100 simultaneous requests", "all succeed or fail cleanly", summary,
              all(s in (200, 429, 502, 503, 504) and "Traceback" not in json.dumps(b)
                  for s, b, _ in replies)),
        check("every request succeeded", 100, codes["200"], codes["200"] == 100),
        check("gateway ready afterwards", 200, healthy, healthy == 200),
    ]


def replica_failure():
    """Kill one of two Query Embedding replicas while requests are flowing."""
    env = {"QUERY_EMBEDDING_REPLICAS": "2", "LLM_MODE": "mock"}
    replies, killed = [], []
    stop = threading.Event()

    def traffic():
        while not stop.is_set():
            status, _, ms = ask(base=BALANCER, timeout=60)
            replies.append((time.time(), status, ms))
            time.sleep(0.2)

    try:
        docker("compose", *SCALE_FILES, "up", "-d", "--no-build", env=env)
        if not wait_for(f"{BALANCER}/health/ready"):
            raise RuntimeError("load balancer did not become ready")
        time.sleep(15)
        thread = threading.Thread(target=traffic)
        thread.start()
        time.sleep(10)
        victim = docker("ps", "--filter",
                        "label=com.docker.compose.service=query-embedding",
                        "--format", "{{.Names}}").split()[0]
        killed.append(time.time())
        docker("kill", victim)
        time.sleep(30)
        stop.set()
        thread.join()
    finally:
        stop.set()
        subprocess.run(["docker", "compose", *SCALE_FILES, "rm", "-sf", "lb"],
                       cwd=ROOT, capture_output=True, check=False)
        docker("compose", "up", "-d", "--no-build")
    wait_for(f"{GATEWAY}/health/ready")
    before = Counter(str(s) for t, s, _ in replies if t < killed[0])
    after = Counter(str(s) for t, s, _ in replies if t >= killed[0])
    last = [s for t, s, _ in replies if t >= killed[0] + 10]
    return [
        check("requests before the kill", "all HTTP 200", dict(before),
              set(before) == {"200"}),
        check("requests after the kill", "at most 2 failures, none after 10 s",
              dict(after),
              sum(n for c, n in after.items() if c != "200") <= 2
              and last and all(s == 200 for s in last)),
    ]


def graceful_shutdown():
    """Stop containers that are serving and check that they exit cleanly."""
    results = []
    for service in ("gateway", "retrieval", "generation"):
        name = f"insurerag-{service}-1"
        docker("compose", "stop", service)
        code = docker("inspect", "-f", "{{.State.ExitCode}}", name).strip()
        docker("compose", "start", service)
        results.append(check(f"{service} stops on SIGTERM", "exit code 0",
                             f"exit code {code}", code == "0"))
    ready = wait_for(f"{GATEWAY}/health/ready")
    results.append(check("stack ready again", True, ready, ready))
    return results


SCENARIOS = {
    "input_validation": input_validation,
    "irrelevant_question": irrelevant_question,
    "missing_context": missing_context,
    "invalid_pdf": invalid_pdf,
    "duplicate_pdf": duplicate_pdf,
    "llm_unavailable": llm_unavailable,
    "high_concurrency": high_concurrency,
    "replica_failure": replica_failure,
    "graceful_shutdown": graceful_shutdown,
    "qdrant_down": qdrant_down,
}


def report(results):
    lines = ["# Reliability test results", "",
             ("Generated by `scripts/run_reliability_tests.py`. Analysis and "
             "limitations: [README.md](README.md)."), "",
             "| Scenario | Check | Expected | Actual | Result |",
             "|---|---|---|---|---|"]
    for name, entry in results.items():
        for c in entry["checks"]:
            actual = json.dumps(c["actual"], ensure_ascii=False)
            actual = actual.replace("|", "\\|")
            if len(actual) > 220:
                actual = actual[:217] + "..."
            lines.append(f"| {name} | {c['check']} | {c['expected']} | {actual} | "
                         f"{'PASS' if c['passed'] else 'FAIL'} |")
    total = [c for e in results.values() for c in e["checks"]]
    lines += ["", f"{sum(c['passed'] for c in total)} of {len(total)} checks passed."]
    (OUTPUT / "report.md").write_text("\n".join(lines) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("scenarios", nargs="*", choices=[*SCENARIOS, []])
    names = parser.parse_args().scenarios or list(SCENARIOS)
    (OUTPUT / "logs").mkdir(parents=True, exist_ok=True)
    path = OUTPUT / "results.json"
    results = json.loads(path.read_text()) if path.exists() else {}
    for name in names:
        start = datetime.now(UTC)
        print(f"== {name}", flush=True)
        try:
            checks = SCENARIOS[name]()
        except Exception as error:  # noqa: BLE001 (a broken scenario is a failure)
            checks = [check("scenario ran", "no error", repr(error), False)]
        logs = subprocess.run(
            ["docker", "compose", "logs", "--no-color", "--since",
             start.strftime("%Y-%m-%dT%H:%M:%SZ"), "gateway", "generation",
             "retrieval", "ingestion", "query-embedding"],
            cwd=ROOT, capture_output=True, text=True, check=False).stdout
        kept = [line[:400] for line in logs.splitlines()
                if '"GET /metrics' not in line and "/health/" not in line]
        (OUTPUT / "logs" / f"{name}.txt").write_text("\n".join(kept[-60:]) + "\n")
        results[name] = {"run_at": start.isoformat(), "checks": checks}
        path.write_text(json.dumps(results, indent=2) + "\n")
        report(results)
        for c in checks:
            print("  ", "PASS" if c["passed"] else "FAIL", c["check"],
                  "->", str(c["actual"])[:200], flush=True)
    return 0 if all(c["passed"] for e in results.values() for c in e["checks"]) else 1


if __name__ == "__main__":
    sys.exit(main())
