"""Benchmark tooling tests. No cluster, network or load test is used."""

import json
import subprocess
from pathlib import Path

import pytest

from scripts import run_benchmarks as rb
from services.gateway.mock_data import retrieve_mock_contexts
from services.gateway.schemas import QueryRequest, QueryResponse
from services.generation import llm
from services.generation.schemas import GenerationRequest, RetrievedChunk

# Importable because run_benchmarks puts load-testing/ on sys.path.
from query_contract import (  # isort: skip
    QUESTIONS,
    REQUIRED_FIELDS,
    SIMULATED_PREFIX,
    build_payload,
    validate_response,
)


def response_body(**overrides):
    body = {
        "request_id": "r1",
        "question": "q",
        "answer": f"{SIMULATED_PREFIX} covered",
        "abstained": False,
        "citations": [],
        "latency_ms": 1.0,
        "retrieved_count": 1,
        "simulated": True,
        "pipeline_mode": "mock",
    }
    return body | overrides


# --- request payload and response validation --------------------------------


def test_payloads_match_gateway_request_schema():
    for question in QUESTIONS:
        payload = build_payload(question)
        assert set(payload) == {"question"}
        QueryRequest.model_validate(payload)


def test_questions_include_answerable_and_off_topic():
    found = [bool(retrieve_mock_contexts(q)) for q in QUESTIONS]
    assert found.count(True) >= 3
    assert False in found


def test_required_fields_match_gateway_response_schema():
    # contexts and usage are only filled when include_contexts is requested.
    optional = {"contexts", "usage"}
    assert REQUIRED_FIELDS == set(QueryResponse.model_fields) - optional


async def test_simulated_prefix_matches_mock_generation(monkeypatch):
    monkeypatch.setattr(llm.settings, "llm_mode", "mock")
    chunk = RetrievedChunk(
        chunk_id="c", document_id="d", document_name="n", page=1, text="t"
    )
    result = await llm.generate_answer(
        GenerationRequest(question="q", contexts=[chunk]), client=None
    )
    assert result.answer.startswith(SIMULATED_PREFIX)


def test_valid_response_passes():
    assert validate_response(200, response_body(), "mock") is None


@pytest.mark.parametrize("mode", ["mock", "real"])
def test_abstention_is_not_a_failure(mode):
    body = response_body(abstained=True, answer="Not enough information.")
    assert validate_response(200, body, mode) is None


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (503, {"detail": "Downstream service unavailable"}, "HTTP 503"),
        (200, None, "Invalid JSON"),
        (200, [], "Invalid JSON"),
        (200, {"answer": "x"}, "missing"),
        (200, response_body(abstained="no"), "abstained"),
        (200, response_body(citations=None), "citations"),
    ],
)
def test_invalid_responses_fail(status, body, expected):
    assert expected in validate_response(status, body)


def test_llm_mode_mismatch_fails_in_both_directions():
    assert "mismatch" in validate_response(200, response_body(), "real")
    real = response_body(answer="Flood damage is covered.")
    assert "mismatch" in validate_response(200, real, "mock")


# --- configuration ----------------------------------------------------------


def test_command_line_defaults_are_the_safe_run():
    config = rb.parse_args([])
    config.validate()
    assert (config.users, config.replicas, config.duration) == (1, 1, 60)
    assert config.mode == "mock"
    assert config.scale is False
    assert config.allow_high_load is False


@pytest.mark.parametrize("users", [0, -5, rb.MAX_USERS + 1])
def test_invalid_user_counts(users):
    with pytest.raises(rb.BenchmarkError, match="--users"):
        rb.Config(users=users, allow_high_load=True).validate()


def test_high_load_needs_explicit_flag():
    with pytest.raises(rb.BenchmarkError, match="--allow-high-load"):
        rb.Config(users=25, spawn_rate=5).validate()
    rb.Config(users=25, spawn_rate=5, allow_high_load=True).validate()


@pytest.mark.parametrize("replicas", [0, -1, rb.MAX_REPLICAS + 1])
def test_invalid_replica_counts(replicas):
    with pytest.raises(rb.BenchmarkError, match="--replicas"):
        rb.Config(replicas=replicas).validate()


@pytest.mark.parametrize(
    "settings",
    [
        {"deployment": "compose", "replicas": 2},
        {"deployment": "compose", "scale": True},
        {"duration": 5},
        {"spawn_rate": 0},
        {"users": 10, "spawn_rate": 0.1},
        {"mode": "fake"},
        {"min_wait": 3, "max_wait": 1},
    ],
)
def test_other_invalid_configurations(settings):
    with pytest.raises(rb.BenchmarkError):
        rb.Config(**settings).validate()


def test_invalid_configuration_writes_nothing(tmp_path):
    with pytest.raises(rb.BenchmarkError):
        rb.run_experiment(rb.Config(users=0, results_dir=tmp_path))
    assert list(tmp_path.iterdir()) == []


# --- fake environment -------------------------------------------------------


def exposition(requests=0, mode="mock", cpu=1.0):
    return (
        "# TYPE rag_gateway_requests_total counter\n"
        f'rag_gateway_requests_total{{status="success",mode="mock"}} {requests}\n'
        "# TYPE rag_generation_requests_total counter\n"
        f'rag_generation_requests_total{{status="success",mode="{mode}"}} '
        f"{requests}\n"
        "# TYPE process_cpu_seconds_total counter\n"
        f"process_cpu_seconds_total {cpu}\n"
        "# TYPE process_resident_memory_bytes gauge\n"
        "process_resident_memory_bytes 52428800\n"
    )


class FakeStack:
    """Stands in for kubectl, git, the HTTP services and Locust."""

    def __init__(self):
        self.replicas = 1
        self.llm_mode = "mock"
        self.served_mode = None  # mode counted by Generation during the load
        self.gateway_status = 200
        self.rollout_fails = False
        self.hpa = False
        self.requests_seen = 20
        self.commands = []
        self.locust_runs = []

    def pod(self, name):
        return {
            "metadata": {"name": name},
            "status": {
                "conditions": [{"type": "Ready", "status": "True"}],
                "containerStatuses": [
                    {"restartCount": 0, "image": "img:dev", "imageID": "sha256:1"}
                ],
            },
        }

    def run(self, args, **kwargs):
        self.commands.append(args)
        code, out = 0, ""
        text = " ".join(args)
        if args[0] == "git":
            out = "abc1234\n"
        elif "get hpa" in text:
            items = [
                {
                    "metadata": {"name": "gateway-hpa"},
                    "spec": {"scaleTargetRef": {"name": "gateway"}},
                }
            ]
            out = json.dumps({"items": items if self.hpa else []})
        elif "scale deployment" in text:
            self.replicas = int(text.split("--replicas=")[1].split()[0])
        elif "rollout status" in text:
            code = 1 if self.rollout_fails else 0
        elif "get deployment gateway" in text:
            out = json.dumps(
                {
                    "spec": {"replicas": self.replicas},
                    "status": {"readyReplicas": self.replicas},
                }
            )
        elif "app=gateway" in text:
            pods = [self.pod(f"gateway-{i}") for i in range(self.replicas)]
            out = json.dumps({"items": pods})
        elif "app=generation" in text:
            out = json.dumps({"items": [self.pod("generation-0")]})
        elif "get service gateway" in text:
            out = json.dumps({"spec": {"ports": [{"nodePort": 30080}]}})
        elif "get nodes" in text:
            address = {"type": "InternalIP", "address": "10.0.0.2"}
            out = json.dumps({"items": [{"status": {"addresses": [address]}}]})
        elif "current-context" in text:
            out = "kind-test\n"
        elif "version" in text:
            out = json.dumps({"serverVersion": {"gitVersion": "v1.0.0"}})
        elif "/proxy/health/ready" in text:
            out = json.dumps({"status": "ready", "mode": self.llm_mode})
        elif "/proxy/metrics" in text:
            ran = bool(self.locust_runs)
            requests = self.requests_seen if ran else 0
            if "gateway-" in text:
                requests //= self.replicas
            out = exposition(
                requests, self.served_mode or self.llm_mode, 2.0 if ran else 1.0
            )
        return subprocess.CompletedProcess(args, code, out, "boom" if code else "")

    def http(self, method, url, **kwargs):
        if url.endswith("/health/ready"):
            return self.gateway_status, json.dumps(
                {"status": "ready", "pipeline_mode": "mock"}
            )
        answer = "Covered." if self.llm_mode == "real" else None
        body = response_body(**({"answer": answer} if answer else {}))
        return 200, json.dumps(body)

    def locust(self, command, env, log):
        self.locust_runs.append((command, env))
        prefix = command[command.index("--csv") + 1]
        Path(f"{prefix}_stats.csv").write_text(
            "Type,Name,Request Count,Failure Count,Median Response Time,"
            "Average Response Time,Requests/s,95%\n"
            ",Aggregated,20,2,10,12.5,1.5,40\n"
        )
        Path(f"{prefix}_failures.csv").write_text("Method,Name,Error\n")

        class Finished:
            returncode = 1  # Locust exits 1 when any request failed

            def wait(self, timeout=None):
                return 1

            def poll(self):
                return 1

        return Finished()


@pytest.fixture
def stack(monkeypatch):
    fake = FakeStack()
    monkeypatch.setattr(rb.subprocess, "run", fake.run)
    monkeypatch.setattr(rb, "http_request", fake.http)
    monkeypatch.setattr(rb, "start_locust", fake.locust)
    monkeypatch.setattr(rb.importlib.util, "find_spec", lambda name: True)
    return fake


def run(tmp_path, **settings):
    return rb.run_experiment(rb.Config(results_dir=tmp_path, **settings))


def index_lines(tmp_path):
    path = tmp_path / "metadata" / "benchmark_runs.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()]


# --- metadata and result files ----------------------------------------------


def test_completed_run_saves_files_and_measurements(stack, tmp_path):
    record = run(tmp_path)

    assert record["status"] == "completed", record["failure_reason"]
    assert record["requests_per_second"] == 1.5
    assert record["average_response_time_ms"] == 12.5
    assert record["p95_response_time_ms"] == 40
    assert record["error_rate_percent"] == 10
    assert record["cpu_utilization_percent"] > 0
    assert record["memory_utilization_mb"] == 50
    assert record["gateway_replicas"] == record["generation_replicas"] == 1
    assert record["target_url"] == "http://10.0.0.2:30080"
    assert any("not scaling" in note for note in record["notes"])

    prefix = tmp_path / record["result_prefix"]
    for suffix in ("_stats.csv", "_failures.csv", "_metrics.json", "_locust.log"):
        assert Path(f"{prefix}{suffix}").exists()
    saved = tmp_path / "metadata" / f"{record['run_id']}.json"
    assert json.loads(saved.read_text()) == json.loads(json.dumps(record, default=str))
    assert [r["run_id"] for r in index_lines(tmp_path)] == [record["run_id"]]


@pytest.mark.parametrize("mode", ["mock", "real"])
def test_mode_labelling(stack, tmp_path, mode):
    stack.llm_mode = mode
    record = run(tmp_path, mode=mode)

    assert record["status"] == "completed", record["failure_reason"]
    assert record["llm_mode"] == mode
    assert record["llm_mode_verified"] is True
    assert record["result_prefix"].startswith(f"{mode}/")
    assert stack.locust_runs[0][1]["BENCHMARK_EXPECTED_LLM_MODE"] == mode


@pytest.mark.parametrize(("actual", "wanted"), [("mock", "real"), ("real", "mock")])
def test_wrong_llm_mode_stops_before_load(stack, tmp_path, actual, wanted):
    stack.llm_mode = actual
    record = run(tmp_path, mode=wanted)

    assert record["status"] == "failed"
    assert f"LLM_MODE={actual}" in record["failure_reason"]
    assert record["llm_mode_verified"] is False
    assert stack.locust_runs == []


def test_requests_served_in_other_mode_invalidate_run(stack, tmp_path):
    stack.served_mode = "real"
    record = run(tmp_path)
    assert record["status"] == "invalid"
    assert "real mode" in record["failure_reason"]


def test_traffic_that_missed_the_deployment_invalidates_run(stack, tmp_path):
    stack.requests_seen = 0
    record = run(tmp_path, url="http://somewhere-else:8000")
    assert record["status"] == "invalid"
    assert "--url" in record["failure_reason"]


def test_existing_results_are_not_overwritten(stack, tmp_path, monkeypatch):
    monkeypatch.setattr(rb, "new_run_id", lambda: "fixed-id")
    first = run(tmp_path)
    stats = tmp_path / f"{first['result_prefix']}_stats.csv"
    stats.write_text("original")

    with pytest.raises(rb.BenchmarkError, match="not overwriting"):
        run(tmp_path)

    assert stats.read_text() == "original"
    assert len(index_lines(tmp_path)) == 1


def test_repeated_runs_get_separate_files(stack, tmp_path):
    first, second = run(tmp_path), run(tmp_path)
    assert first["result_prefix"] != second["result_prefix"]
    assert len(index_lines(tmp_path)) == 2


# --- failure handling -------------------------------------------------------


def test_gateway_not_ready(stack, tmp_path):
    stack.gateway_status = 503
    record = run(tmp_path)

    assert record["status"] == "failed"
    assert "Gateway is not ready" in record["failure_reason"]
    assert record["requests_per_second"] is None
    assert stack.locust_runs == []
    assert index_lines(tmp_path)[0]["status"] == "failed"


def test_rollout_failure(stack, tmp_path):
    stack.rollout_fails = True
    record = run(tmp_path, replicas=2, scale=True)

    assert record["status"] == "failed"
    assert "rollout failed" in record["failure_reason"]
    assert stack.locust_runs == []


def test_never_scales_without_flag(stack, tmp_path):
    record = run(tmp_path, replicas=2)

    assert record["status"] == "failed"
    assert "--scale" in record["failure_reason"]
    assert not any("scale" in command for command in stack.commands)


def test_scales_when_enabled(stack, tmp_path):
    record = run(tmp_path, replicas=4, scale=True)

    assert record["status"] == "completed", record["failure_reason"]
    assert record["gateway_replicas"] == 4
    assert len(record["gateway_requests_by_instance"]) == 4
    assert any("--replicas=4" in command for command in stack.commands)


def test_hpa_blocks_run_unless_allowed(stack, tmp_path):
    stack.hpa = True
    assert "HorizontalPodAutoscaler" in run(tmp_path)["failure_reason"]
    assert stack.locust_runs == []
    assert run(tmp_path, allow_hpa=True)["status"] == "completed"


# --- parsing ----------------------------------------------------------------


def test_resource_units():
    assert rb.parse_cpu_millicores("250m") == 250
    assert rb.parse_cpu_millicores("1") == 1000
    assert rb.parse_memory_mib("51Mi") == 51
    assert rb.parse_memory_mib("1.5GiB ") == 1536


def test_partial_resource_samples_are_ignored():
    usage = {"cpu_percent": 10.0, "memory_mb": 50.0}
    samples = [
        {"instances": {"a": usage, "b": usage}},
        {"instances": {"a": usage}},
    ]
    summary = rb.summarise_samples(samples, ["a", "b"])
    assert summary["samples"] == 1
    assert summary["mean_cpu_percent"] == 20
    assert rb.summarise_samples([], ["a"]) is None
