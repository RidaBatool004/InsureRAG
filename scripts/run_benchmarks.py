"""Run ONE InsureRAG load-test experiment and save its measurements.

Safe default (1 user, 1 Gateway replica, 60 s, mock LLM, Kubernetes):

    uv run --group benchmark python scripts/run_benchmarks.py

See docs/load-testing.md. The runner never reads .env and never runs more
than one experiment per invocation.
"""

import argparse
import csv
import fcntl
import importlib.util
import json
import math
import os
import platform
import subprocess
import sys
import tempfile
import time
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx
from prometheus_client.parser import text_string_to_metric_families

ROOT = Path(__file__).resolve().parents[1]
LOAD_TESTING = ROOT / "load-testing"
sys.path.insert(0, str(LOAD_TESTING))

from query_contract import (
    PREFLIGHT_QUESTION,
    QUERY_PATH,
    build_payload,
    validate_response,
)

LOCUSTFILE = LOAD_TESTING / "locustfile.py"
DEFAULT_RESULTS = LOAD_TESTING / "results"

HIGH_LOAD_USERS = 10  # more than this needs --allow-high-load
MAX_USERS = 1000
MAX_REPLICAS = 8
PROMETHEUS_SCRAPE_SECONDS = 15  # infrastructure/monitoring/prometheus

SCALING_NOTE = (
    "Only the Gateway replica count is varied. Generation and other downstream "
    "services stay at their configured replica counts, so this measures Gateway "
    "scaling, not scaling of the whole RAG pipeline."
)


class BenchmarkError(Exception):
    """The experiment cannot run, or cannot be trusted."""


# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------


@dataclass
class Config:
    users: int = 1
    replicas: int = 1
    duration: int = 60
    spawn_rate: float = 1.0
    mode: str = "mock"
    pipeline_mode: str = "mock"
    deployment: str = "kubernetes"
    url: str | None = None
    scale: bool = False
    allow_high_load: bool = False
    allow_hpa: bool = False
    namespace: str = "insurerag"
    kube_context: str | None = None
    compose_project: str = "insurerag"
    prometheus_url: str = "http://localhost:9090"
    results_dir: Path = DEFAULT_RESULTS
    min_wait: float = 1.0
    max_wait: float = 3.0
    keepalive: bool | None = None
    sample_interval: float = 10.0
    rollout_timeout: int = 180

    def __post_init__(self):
        if self.keepalive is None:
            # New connections on Kubernetes so requests spread across pods.
            self.keepalive = self.deployment != "kubernetes"

    def validate(self):
        if not 1 <= self.users <= MAX_USERS:
            raise BenchmarkError(f"--users must be between 1 and {MAX_USERS}")
        if self.users > HIGH_LOAD_USERS and not self.allow_high_load:
            raise BenchmarkError(
                f"{self.users} users may overload a small laptop. Pass "
                "--allow-high-load to run it anyway."
            )
        if not 1 <= self.replicas <= MAX_REPLICAS:
            raise BenchmarkError(
                f"--replicas must be between 1 and {MAX_REPLICAS}"
            )
        if not 0 < self.spawn_rate <= 100:
            raise BenchmarkError("--spawn-rate must be above 0 and at most 100")
        if not 10 <= self.duration <= 3600:
            raise BenchmarkError("--duration must be between 10 and 3600 seconds")
        if self.users / self.spawn_rate >= self.duration:
            raise BenchmarkError(
                "--duration ends before all users have spawned; raise "
                "--spawn-rate or --duration"
            )
        if self.mode not in ("mock", "real"):
            raise BenchmarkError("--mode must be mock or real")
        if self.pipeline_mode not in ("mock", "real"):
            raise BenchmarkError("--pipeline-mode must be mock or real")
        if self.deployment not in ("kubernetes", "compose"):
            raise BenchmarkError("--deployment must be kubernetes or compose")
        if self.deployment == "compose":
            if self.replicas != 1:
                raise BenchmarkError(
                    "Docker Compose supports only 1 Gateway replica here (it "
                    "publishes a fixed host port). Use --deployment kubernetes."
                )
            if self.scale:
                raise BenchmarkError("--scale only applies to Kubernetes")
        if not 0 <= self.min_wait <= self.max_wait:
            raise BenchmarkError("Need 0 <= --min-wait <= --max-wait")
        if self.sample_interval < 1:
            raise BenchmarkError("--sample-interval must be at least 1 second")


# --------------------------------------------------------------------------
# External access (subprocess and HTTP)
# --------------------------------------------------------------------------


def run_command(args: list[str], timeout: float = 30) -> str:
    """Run a command without a shell and return stdout."""
    shown = " ".join(args)
    try:
        result = subprocess.run(
            args, capture_output=True, text=True, timeout=timeout, check=False
        )
    except FileNotFoundError:
        raise BenchmarkError(f"Command not found: {args[0]}") from None
    except subprocess.TimeoutExpired:
        raise BenchmarkError(f"Timed out after {timeout}s: {shown}") from None
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()[-500:]
        raise BenchmarkError(f"Command failed: {shown}\n{detail}")
    return result.stdout


def http_request(
    method: str, url: str, timeout: float = 10, **kwargs
) -> tuple[int, str]:
    try:
        response = httpx.request(method, url, timeout=timeout, **kwargs)
    except httpx.HTTPError as error:
        raise BenchmarkError(
            f"Cannot reach {url} ({type(error).__name__})"
        ) from None
    return response.status_code, response.text


def parse_json(text: str):
    try:
        return json.loads(text)
    except ValueError:
        return None


def start_locust(args: list[str], env: dict, log) -> subprocess.Popen:
    return subprocess.Popen(args, env=env, stdout=log, stderr=subprocess.STDOUT)


# --------------------------------------------------------------------------
# Deployments
# --------------------------------------------------------------------------


class Kubernetes:
    def __init__(self, config: Config):
        self.config = config

    def kubectl(self, *args: str, timeout: float = 30) -> str:
        command = ["kubectl"]
        if self.config.kube_context:
            command += ["--context", self.config.kube_context]
        return run_command([*command, *args], timeout=timeout)

    def get(self, *args: str) -> dict:
        return json.loads(
            self.kubectl(
                "get", *args, "-n", self.config.namespace, "-o", "json"
            )
        )

    def pods(self, app: str) -> list[dict]:
        """Ready, non-terminating pods of one application."""
        found = []
        for pod in self.get("pods", "-l", f"app={app}")["items"]:
            ready = any(
                c["type"] == "Ready" and c["status"] == "True"
                for c in pod["status"].get("conditions", [])
            )
            if ready and not pod["metadata"].get("deletionTimestamp"):
                statuses = pod["status"].get("containerStatuses", [])
                found.append(
                    {
                        "name": pod["metadata"]["name"],
                        "restarts": sum(s["restartCount"] for s in statuses),
                        "image": statuses[0]["image"] if statuses else None,
                        "image_id": statuses[0]["imageID"] if statuses else None,
                    }
                )
        return found

    def hpa_names(self) -> list[str]:
        return [
            item["metadata"]["name"]
            for item in self.get("hpa")["items"]
            if item["spec"]["scaleTargetRef"]["name"] == "gateway"
        ]

    def prepare(self, record: dict):
        config = self.config
        namespace = config.namespace

        hpas = self.hpa_names()
        record["hpa_present"] = bool(hpas)
        if hpas and not config.allow_hpa:
            raise BenchmarkError(
                f"HorizontalPodAutoscaler {', '.join(hpas)} controls the "
                "Gateway and would change the replica count mid-experiment.\n"
                f"Remove it:  kubectl delete hpa {' '.join(hpas)} -n {namespace}\n"
                "Restore it: kubectl apply -f "
                "infrastructure/kubernetes/autoscaling/gateway-hpa.yaml\n"
                "(or pass --allow-hpa to run with it and have the replica "
                "count checked)"
            )

        if config.scale:
            require_llm_mode(config, self)  # fail before touching the cluster
            print(f"Scaling gateway to {config.replicas} replica(s)...")
            self.kubectl(
                "scale", "deployment", "gateway",
                f"--replicas={config.replicas}", "-n", namespace,
            )
            try:
                self.kubectl(
                    "rollout", "status", "deployment/gateway", "-n", namespace,
                    f"--timeout={config.rollout_timeout}s",
                    timeout=config.rollout_timeout + 15,
                )
            except BenchmarkError as error:
                raise BenchmarkError(f"Gateway rollout failed. {error}") from None

        deployment = self.get("deployment", "gateway")
        desired = deployment["spec"]["replicas"]
        ready = deployment["status"].get("readyReplicas", 0)
        if desired != config.replicas or ready != config.replicas:
            hint = "" if config.scale else " Pass --scale to let the runner scale."
            raise BenchmarkError(
                f"Requested {config.replicas} Gateway replica(s) but the "
                f"deployment has {desired} desired and {ready} ready.{hint}"
            )

        gateway = self.pods("gateway")
        generation = self.pods("generation")
        if len(gateway) != config.replicas:
            raise BenchmarkError(
                f"Expected {config.replicas} ready Gateway pod(s), found "
                f"{len(gateway)}. Check: kubectl get pods -n {namespace}"
            )
        if not generation:
            raise BenchmarkError("No ready Generation pod")

        record["gateway_replicas"] = len(gateway)
        record["generation_replicas"] = len(generation)
        record["kube_context"] = (
            config.kube_context or self.kubectl("config", "current-context").strip()
        )
        version = parse_json(self.kubectl("version", "-o", "json")) or {}
        record["kubernetes_version"] = version.get("serverVersion", {}).get(
            "gitVersion"
        )
        record["images"] = {
            "gateway": {k: gateway[0][k] for k in ("image", "image_id")},
            "generation": {k: generation[0][k] for k in ("image", "image_id")},
        }
        self.baseline = {"gateway": gateway, "generation": generation}

    def target_url(self) -> str:
        """The NodePort on a node IP, which load-balances across pods.

        `kubectl port-forward` is unsuitable: it sends everything to one pod.
        """
        service = self.get("service", "gateway")
        node_port = service["spec"]["ports"][0].get("nodePort")
        nodes = json.loads(self.kubectl("get", "nodes", "-o", "json"))["items"]
        addresses = [
            a["address"]
            for node in nodes
            for a in node["status"]["addresses"]
            if a["type"] == "InternalIP"
        ]
        if not node_port or not addresses:
            raise BenchmarkError("No NodePort/node IP found; pass --url")
        return f"http://{addresses[0]}:{node_port}"

    def _pod_proxy(self, kind: str, name: str, path: str) -> str:
        return self.kubectl(
            "get", "--raw",
            f"/api/v1/namespaces/{self.config.namespace}/{kind}/"
            f"{name}:8000/proxy{path}",
        )

    def generation_health(self) -> dict:
        return json.loads(
            self._pod_proxy("services", "generation", "/health/ready")
        )

    def metrics_text(self, instance: str) -> str:
        return self._pod_proxy("pods", instance, "/metrics")

    def instances(self) -> dict[str, list[str]]:
        return {
            app: [p["name"] for p in pods] for app, pods in self.baseline.items()
        }

    def resource_sample(self) -> dict[str, dict]:
        wanted = {n for names in self.instances().values() for n in names}
        output = self.kubectl(
            "top", "pods", "-n", self.config.namespace, "--no-headers"
        )
        sample = {}
        for line in output.splitlines():
            name, cpu, memory = line.split()[:3]
            if name in wanted:
                sample[name] = {
                    # 1000m = one core = 100 %
                    "cpu_percent": parse_cpu_millicores(cpu) / 10,
                    "memory_mb": parse_memory_mib(memory),
                }
        return sample

    def changes(self) -> list[str]:
        def identity(pods):
            return sorted((p["name"], p["restarts"]) for p in pods)

        return [
            f"{app} pods changed or restarted during the run"
            for app, before in self.baseline.items()
            if identity(before) != identity(self.pods(app))
        ]


class Compose:
    def __init__(self, config: Config):
        self.config = config
        self.containers: dict[str, str] = {}

    def _find(self, service: str) -> str:
        names = run_command(
            [
                "docker", "ps",
                "--filter",
                f"label=com.docker.compose.project={self.config.compose_project}",
                "--filter", f"label=com.docker.compose.service={service}",
                "--format", "{{.Names}}",
            ]
        ).split()
        if len(names) != 1:
            raise BenchmarkError(
                f"Expected one running Compose '{service}' container, found "
                f"{len(names)}"
            )
        return names[0]

    def _address(self, service: str) -> str:
        output = run_command(["docker", "port", self.containers[service], "8000"])
        return "http://" + output.split()[0].replace("0.0.0.0", "127.0.0.1")

    def _state(self, name: str) -> str:
        # Use --format: a full `docker inspect` would include the API key.
        return run_command(
            [
                "docker", "inspect", "--format",
                "{{.Image}} {{.State.StartedAt}} {{.RestartCount}}", name,
            ]
        ).strip()

    def prepare(self, record: dict):
        for service in ("gateway", "generation"):
            self.containers[service] = self._find(service)
        self.state = {s: self._state(n) for s, n in self.containers.items()}
        record["gateway_replicas"] = 1
        record["generation_replicas"] = 1
        record["images"] = {
            s: {"image_id": state.split()[0]} for s, state in self.state.items()
        }

    def target_url(self) -> str:
        return self._address("gateway")

    def generation_health(self) -> dict:
        _, text = http_request("GET", self._address("generation") + "/health/ready")
        return parse_json(text) or {}

    def metrics_text(self, instance: str) -> str:
        service = next(s for s, n in self.containers.items() if n == instance)
        status, text = http_request("GET", self._address(service) + "/metrics")
        if status != 200:
            raise BenchmarkError(f"/metrics of {instance} returned {status}")
        return text

    def instances(self) -> dict[str, list[str]]:
        return {service: [name] for service, name in self.containers.items()}

    def resource_sample(self) -> dict[str, dict]:
        output = run_command(
            [
                "docker", "stats", "--no-stream", "--format", "{{json .}}",
                *self.containers.values(),
            ]
        )
        sample = {}
        for line in output.splitlines():
            row = json.loads(line)
            sample[row["Name"]] = {
                "cpu_percent": float(row["CPUPerc"].rstrip("%")),
                "memory_mb": parse_memory_mib(row["MemUsage"].split("/")[0]),
            }
        return sample

    def changes(self) -> list[str]:
        return [
            f"{service} container was restarted or replaced during the run"
            for service, name in self.containers.items()
            if self._state(name) != self.state[service]
        ]


def parse_cpu_millicores(value: str) -> float:
    if value.endswith("m"):
        return float(value[:-1])
    if value.endswith("n"):
        return float(value[:-1]) / 1_000_000
    return float(value) * 1000


def parse_memory_mib(value: str) -> float:
    value = value.strip()
    units = {
        "GiB": 1024, "MiB": 1, "KiB": 1 / 1024,
        "Gi": 1024, "Mi": 1, "Ki": 1 / 1024,
        "B": 1 / 1024**2,
    }
    for suffix, factor in units.items():
        if value.endswith(suffix):
            return float(value[: -len(suffix)]) * factor
    raise ValueError(f"Unknown memory unit: {value}")


# --------------------------------------------------------------------------
# Measurements
# --------------------------------------------------------------------------


def parse_metrics(text: str) -> list[dict]:
    wanted = []
    for family in text_string_to_metric_families(text):
        for sample in family.samples:
            name = sample.name
            if not name.startswith(("rag_", "process_")):
                continue
            if name.endswith(("_bucket", "_created")):
                continue
            wanted.append(
                {"name": name, "labels": sample.labels, "value": sample.value}
            )
    return wanted


def metric_value(samples: list[dict], name: str, **labels) -> float:
    return sum(
        s["value"]
        for s in samples
        if s["name"] == name
        and all(s["labels"].get(k) == v for k, v in labels.items())
    )


def snapshot(deployment) -> dict[str, dict]:
    return {
        service: {
            name: parse_metrics(deployment.metrics_text(name)) for name in names
        }
        for service, names in deployment.instances().items()
    }


def summarise_snapshots(before: dict, after: dict, elapsed: float) -> dict:
    """Counter increases over the run, taken from each instance's /metrics."""

    def delta(service: str, name: str, **labels) -> float:
        return sum(
            metric_value(samples, name, **labels)
            - metric_value(before[service][instance], name, **labels)
            for instance, samples in after[service].items()
        )

    def mean_ms(service: str, name: str) -> float | None:
        count = delta(service, f"{name}_count")
        if count <= 0:
            return None
        return delta(service, f"{name}_sum") / count * 1000

    per_pod = {
        instance: metric_value(samples, "rag_gateway_requests_total")
        - metric_value(
            before["gateway"][instance], "rag_gateway_requests_total"
        )
        for instance, samples in after["gateway"].items()
    }
    cpu = {
        service: delta(service, "process_cpu_seconds_total") / elapsed * 100
        for service in after
    }
    return {
        "gateway_requests_by_instance": per_pod,
        "gateway_requests": sum(per_pod.values()),
        "gateway_abstentions": delta("gateway", "rag_gateway_abstentions_total"),
        "gateway_mean_latency_ms": mean_ms("gateway", "rag_query_duration_seconds"),
        "generation_requests_by_mode": {
            mode: delta("generation", "rag_generation_requests_total", mode=mode)
            for mode in ("mock", "real")
        },
        "generation_mean_latency_ms": mean_ms(
            "generation", "rag_generation_duration_seconds"
        ),
        "llm_input_tokens": delta(
            "generation", "rag_llm_tokens_total", direction="input"
        ),
        "llm_output_tokens": delta(
            "generation", "rag_llm_tokens_total", direction="output"
        ),
        "process_cpu_percent": cpu,
        "process_resident_memory_mb": {
            service: sum(
                metric_value(s, "process_resident_memory_bytes")
                for s in instances.values()
            )
            / 1024**2
            for service, instances in after.items()
        },
    }


def summarise_samples(samples: list[dict], names: list[str]) -> dict | None:
    """Mean and peak of one service's total usage across the samples."""
    totals = [
        {
            key: sum(s["instances"][n][key] for n in names)
            for key in ("cpu_percent", "memory_mb")
        }
        for s in samples
        # Skip partial samples: a sum over fewer pods would look too low.
        if all(n in s["instances"] for n in names)
    ]
    if not totals:
        return None
    return {
        "samples": len(totals),
        **{
            f"{stat}_{key}": round(function([t[key] for t in totals]), 2)
            for key in ("cpu_percent", "memory_mb")
            for stat, function in (
                ("mean", lambda v: sum(v) / len(v)),
                ("peak", max),
            )
        },
    }


def query_prometheus(config: Config, start: float, end: float) -> dict:
    window = f"{math.ceil(end - start) + PROMETHEUS_SCRAPE_SECONDS}s"
    queries = {
        "gateway_requests": (
            f"sum(increase(rag_gateway_requests_total[{window}]))"
        ),
        "gateway_p95_latency_seconds": (
            "histogram_quantile(0.95, sum by (le) "
            f"(increase(rag_query_duration_seconds_bucket[{window}])))"
        ),
        "generation_p95_latency_seconds": (
            "histogram_quantile(0.95, sum by (le) "
            f"(increase(rag_generation_duration_seconds_bucket[{window}])))"
        ),
        "gateway_cpu_cores": (
            f'sum(rate(process_cpu_seconds_total{{job="gateway"}}[{window}]))'
        ),
        "gateway_peak_resident_bytes": (
            "sum(max_over_time("
            f'process_resident_memory_bytes{{job="gateway"}}[{window}]))'
        ),
    }
    results = {"window": window, "values": {}}
    for name, query in queries.items():
        status, text = http_request(
            "GET",
            config.prometheus_url + "/api/v1/query",
            params={"query": query, "time": end + PROMETHEUS_SCRAPE_SECONDS},
        )
        data = parse_json(text) or {}
        if status != 200 or data.get("status") != "success":
            raise BenchmarkError(f"Prometheus query failed: {name}")
        result = data["data"]["result"]
        value = float(result[0]["value"][1]) if result else None
        results["values"][name] = (
            value if value is not None and math.isfinite(value) else None
        )
    return results


def read_locust_stats(prefix: Path) -> dict:
    path = Path(f"{prefix}_stats.csv")
    if not path.exists():
        raise BenchmarkError("Locust produced no statistics file")
    with path.open(newline="") as handle:
        for row in csv.DictReader(handle):
            if row["Name"] == "Aggregated":
                break
        else:
            raise BenchmarkError("No 'Aggregated' row in the Locust statistics")

    count = int(row["Request Count"])
    if count == 0:
        raise BenchmarkError("Locust completed no requests")
    failures = int(row["Failure Count"])

    def number(column):
        return None if row[column] in ("", "N/A") else float(row[column])

    return {
        "request_count": count,
        "failure_count": failures,
        "requests_per_second": number("Requests/s"),
        "average_response_time_ms": number("Average Response Time"),
        "median_response_time_ms": number("Median Response Time"),
        "p95_response_time_ms": number("95%"),
        "error_rate_percent": failures / count * 100,
    }


def host_info() -> dict:
    info = {
        "os": platform.platform(),
        "python": platform.python_version(),
        "logical_cpus": os.cpu_count(),
    }
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                info["cpu"] = line.split(":", 1)[1].strip()
                break
        memory = dict(
            line.split(":", 1)
            for line in Path("/proc/meminfo").read_text().splitlines()
        )
        for key, label in (
            ("MemTotal", "memory_total_mb"),
            ("MemAvailable", "memory_available_mb"),
            ("SwapTotal", "swap_total_mb"),
            ("SwapFree", "swap_free_mb"),
        ):
            info[label] = int(memory[key].split()[0]) // 1024
    except (OSError, KeyError):
        pass
    return info


# --------------------------------------------------------------------------
# Experiment
# --------------------------------------------------------------------------


def new_run_id() -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}-{uuid.uuid4().hex[:6]}"


def new_record(config: Config, run_id: str) -> dict:
    settings = {
        k: v for k, v in asdict(config).items() if k != "results_dir"
    }
    return {
        "run_id": run_id,
        "timestamp": datetime.now(UTC).isoformat(),
        "deployment": config.deployment,
        "users": config.users,
        "spawn_rate": config.spawn_rate,
        "duration_seconds": config.duration,
        "gateway_replicas": None,
        "generation_replicas": None,
        "llm_mode": config.mode,
        "llm_mode_verified": False,
        "pipeline_mode": config.pipeline_mode,
        "requests_per_second": None,
        "average_response_time_ms": None,
        "p95_response_time_ms": None,
        "error_rate_percent": None,
        "cpu_utilization_percent": None,
        "memory_utilization_mb": None,
        "status": "pending",
        "failure_reason": None,
        "notes": [SCALING_NOTE],
        "settings": settings,
    }


class ResultFiles:
    """Unique output paths for one run; existing files are never replaced."""

    def __init__(self, config: Config, run_id: str):
        self.root = config.results_dir
        name = (
            f"replica{config.replicas}_users{config.users}_"
            f"{config.deployment}_{run_id}"
        )
        self.prefix = self.root / config.mode / name
        self.metadata = self.root / "metadata" / f"{run_id}.json"
        self.index = self.root / "metadata" / "benchmark_runs.jsonl"
        self.metrics = Path(f"{self.prefix}_metrics.json")
        self.log = Path(f"{self.prefix}_locust.log")

    def reserve(self):
        self.prefix.parent.mkdir(parents=True, exist_ok=True)
        self.metadata.parent.mkdir(parents=True, exist_ok=True)
        existing = list(self.prefix.parent.glob(self.prefix.name + "_*"))
        if existing or self.metadata.exists():
            raise BenchmarkError(
                f"Results already exist for {self.prefix.name}; not overwriting"
            )
        self.metadata.open("x").close()

    def save(self, record: dict):
        self.metadata.write_text(json.dumps(record, indent=2) + "\n")
        with self.index.open("a") as handle:
            handle.write(json.dumps(record) + "\n")


def require_llm_mode(config: Config, deployment):
    actual = deployment.generation_health().get("mode")
    if actual != config.mode:
        raise BenchmarkError(
            f"Generation runs LLM_MODE={actual}, but --mode is {config.mode}. "
            "Reconfigure the Generation service first (docs/load-testing.md); "
            "real mode needs GROQ_API_KEY."
        )


def check_services(config: Config, deployment, url: str, record: dict):
    """Refuse to start unless the stack is healthy and in the requested modes."""
    status, text = http_request("GET", url + "/health/ready")
    if status != 200:
        raise BenchmarkError(
            f"Gateway is not ready: GET {url}/health/ready returned {status} "
            f"{text[:200]}"
        )
    pipeline = (parse_json(text) or {}).get("pipeline_mode")
    if pipeline != config.pipeline_mode:
        raise BenchmarkError(
            f"Gateway runs PIPELINE_MODE={pipeline}, but this experiment asks "
            f"for {config.pipeline_mode}"
        )

    require_llm_mode(config, deployment)

    # One end-to-end request. In real mode this is one Groq call.
    status, text = http_request(
        "POST",
        url + QUERY_PATH,
        timeout=130,
        json=build_payload(PREFLIGHT_QUESTION),
    )
    body = parse_json(text)
    error = validate_response(status, body, config.mode)
    if error:
        raise BenchmarkError(f"Preflight query failed: {error}")
    if config.mode == config.pipeline_mode == "mock" and body["abstained"]:
        raise BenchmarkError("Preflight query abstained unexpectedly")
    record["llm_mode_verified"] = True


def run_load(
    config: Config, deployment, url: str, files: ResultFiles
) -> tuple[int, list[dict], str | None]:
    """Run headless Locust, sampling resources until it exits."""
    command = [
        sys.executable, "-m", "locust",
        "-f", str(LOCUSTFILE),
        "--headless",
        "--host", url,
        "--users", str(config.users),
        "--spawn-rate", str(config.spawn_rate),
        "--run-time", f"{config.duration}s",
        "--stop-timeout", "30",
        "--csv", str(files.prefix),
    ]
    env = {
        **os.environ,
        "BENCHMARK_EXPECTED_LLM_MODE": config.mode,
        "BENCHMARK_MIN_WAIT": str(config.min_wait),
        "BENCHMARK_MAX_WAIT": str(config.max_wait),
        "BENCHMARK_NEW_CONNECTIONS": "0" if config.keepalive else "1",
    }
    samples, sample_error = [], None
    with files.log.open("x") as log:
        process = start_locust(command, env, log)
        started = time.monotonic()
        deadline = started + config.duration + 180
        try:
            while True:
                try:
                    process.wait(timeout=config.sample_interval)
                    break
                except subprocess.TimeoutExpired:
                    pass
                if time.monotonic() > deadline:
                    raise BenchmarkError("Locust did not stop in time")
                try:
                    samples.append(
                        {
                            "elapsed_seconds": round(time.monotonic() - started, 1),
                            "instances": deployment.resource_sample(),
                        }
                    )
                except (BenchmarkError, ValueError, KeyError) as error:
                    sample_error = str(error)
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=30)
    return process.returncode, samples, sample_error


def execute(config: Config, record: dict, files: ResultFiles):
    if importlib.util.find_spec("locust") is None:
        raise BenchmarkError(
            "Locust is not installed. Run: uv sync --group benchmark"
        )

    deployment = (
        Kubernetes(config) if config.deployment == "kubernetes" else Compose(config)
    )
    deployment.prepare(record)
    url = (config.url or deployment.target_url()).rstrip("/")
    record["target_url"] = url
    check_services(config, deployment, url, record)

    record["host"] = host_info()
    low_memory = record["host"].get("memory_available_mb", 10**6) < 1024
    full_swap = record["host"].get("swap_free_mb", 10**6) < 256
    if low_memory or full_swap:
        warning = (
            "Host was short of memory at the start (see host.*); latency "
            "results may be distorted by swapping."
        )
        record["notes"].append(warning)
        print(f"WARNING: {warning}")

    before = snapshot(deployment)
    start_wall, start = time.time(), time.monotonic()
    print(
        f"Running {config.users} user(s) for {config.duration}s against {url} "
        f"({config.mode} LLM, {config.replicas} Gateway replica(s))..."
    )
    exit_code, samples, sample_error = run_load(config, deployment, url, files)
    elapsed, end_wall = time.monotonic() - start, time.time()
    after = snapshot(deployment)

    record["locust_exit_code"] = exit_code
    record.update(read_locust_stats(files.prefix))
    measured = summarise_snapshots(before, after, elapsed)

    resources = {
        service: summarise_samples(samples, names)
        for service, names in deployment.instances().items()
    }
    sample_source = (
        "kubectl top (Metrics Server)"
        if config.deployment == "kubernetes"
        else "docker stats"
    )

    # Percent of one CPU core, summed over all Gateway replicas.
    record["cpu_utilization_percent"] = round(
        measured["process_cpu_percent"]["gateway"], 2
    )
    record["cpu_source"] = "gateway process_cpu_seconds_total over the run"
    record["generation_cpu_utilization_percent"] = round(
        measured["process_cpu_percent"]["generation"], 2
    )
    if resources["gateway"]:
        record["memory_utilization_mb"] = resources["gateway"]["mean_memory_mb"]
        record["memory_source"] = f"mean of {sample_source} samples (MiB)"
    else:
        record["memory_utilization_mb"] = round(
            measured["process_resident_memory_mb"]["gateway"], 2
        )
        record["memory_source"] = "gateway process resident memory after the run"
        record["notes"].append(
            f"{sample_source} samples unavailable: {sample_error or 'none taken'}"
        )
    record["llm_input_tokens"] = int(measured["llm_input_tokens"])
    record["llm_output_tokens"] = int(measured["llm_output_tokens"])
    record["abstentions"] = int(measured["gateway_abstentions"])
    record["gateway_requests_by_instance"] = measured[
        "gateway_requests_by_instance"
    ]

    prometheus = {"available": False}
    if config.deployment == "compose":
        try:
            time.sleep(PROMETHEUS_SCRAPE_SECONDS + 1)  # wait for last scrape
            prometheus = {
                "available": True,
                **query_prometheus(config, start_wall, end_wall),
            }
        except BenchmarkError as error:
            prometheus["reason"] = str(error)
    else:
        prometheus["reason"] = (
            "Prometheus only scrapes the Docker Compose services; Kubernetes "
            "values come from each pod's /metrics endpoint"
        )

    files.metrics.write_text(
        json.dumps(
            {
                "instance_metric_deltas": measured,
                "resource_source": sample_source,
                "resource_summary": resources,
                "resource_samples": samples,
                "resource_sample_error": sample_error,
                "prometheus": prometheus,
                "raw_snapshots": {"before": before, "after": after},
            },
            indent=2,
        )
        + "\n"
    )

    problems = deployment.changes()
    other = "real" if config.mode == "mock" else "mock"
    if measured["generation_requests_by_mode"][other] > 0:
        problems.append(f"Generation served requests in {other} mode")
    failures_csv = Path(f"{files.prefix}_failures.csv")
    if failures_csv.exists() and "LLM mode mismatch" in failures_csv.read_text():
        problems.append("Responses came from the wrong LLM mode")
    expected = record["request_count"] - record["failure_count"]
    if measured["gateway_requests"] < expected:
        problems.append(
            f"The inspected Gateway instances counted "
            f"{int(measured['gateway_requests'])} requests but Locust had "
            f"{expected} successes; does --url point at this deployment?"
        )
    if exit_code not in (0, 1):
        problems.append(f"Locust exited with code {exit_code}")

    if problems:
        record["status"] = "invalid"
        record["failure_reason"] = "; ".join(problems)
    else:
        record["status"] = "completed"


def run_experiment(config: Config) -> dict:
    config.validate()
    run_id = new_run_id()
    files = ResultFiles(config, run_id)
    files.reserve()
    record = new_record(config, run_id)
    try:
        record["git_commit"] = run_command(
            ["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"]
        ).strip()
        record["git_uncommitted_changes"] = bool(
            run_command(["git", "-C", str(ROOT), "status", "--porcelain"]).strip()
        )
        execute(config, record, files)
    except KeyboardInterrupt:
        record["status"] = "interrupted"
        record["failure_reason"] = "Interrupted by the user"
    except Exception as error:  # noqa: BLE001 - every failure must be recorded
        record["status"] = "failed"
        record["failure_reason"] = (
            str(error)
            if isinstance(error, BenchmarkError)
            else f"{type(error).__name__}: {error}"
        )
    record["result_prefix"] = os.path.relpath(files.prefix, files.root)
    files.save(record)
    return record


def parse_args(argv=None) -> Config:
    defaults = Config()
    parser = argparse.ArgumentParser(
        description="Run one InsureRAG benchmark experiment."
    )
    add = parser.add_argument
    add("--users", type=int, default=defaults.users)
    add("--replicas", type=int, default=defaults.replicas,
        help="Gateway replicas expected (or set, with --scale)")
    add("--duration", type=int, default=defaults.duration, help="seconds")
    add("--spawn-rate", type=float, default=defaults.spawn_rate)
    add("--mode", choices=["mock", "real"], default=defaults.mode,
        help="LLM mode the Generation service must already be running")
    add("--pipeline-mode", choices=["mock", "real"],
        default=defaults.pipeline_mode,
        help="PIPELINE_MODE the Gateway must already be running")
    add("--deployment", choices=["kubernetes", "compose"],
        default=defaults.deployment)
    add("--url", help="Gateway URL (default: discovered from the deployment)")
    add("--scale", action="store_true",
        help="allow `kubectl scale deployment gateway`")
    add("--allow-high-load", action="store_true",
        help=f"required above {HIGH_LOAD_USERS} users")
    add("--allow-hpa", action="store_true",
        help="run although an HPA targets the Gateway")
    add("--namespace", default=defaults.namespace)
    add("--kube-context", help="default: the current kubectl context")
    add("--compose-project", default=defaults.compose_project)
    add("--prometheus-url", default=defaults.prometheus_url)
    add("--results-dir", type=Path, default=defaults.results_dir)
    add("--min-wait", type=float, default=defaults.min_wait)
    add("--max-wait", type=float, default=defaults.max_wait)
    add("--keepalive", action=argparse.BooleanOptionalAction,
        help="reuse connections (default: off on Kubernetes, on for Compose)")
    add("--sample-interval", type=float, default=defaults.sample_interval)
    add("--rollout-timeout", type=int, default=defaults.rollout_timeout)
    return Config(**vars(parser.parse_args(argv)))


def main(argv=None) -> int:
    config = parse_args(argv)
    try:
        lock_path = Path(tempfile.gettempdir()) / "insurerag-benchmark.lock"
        with lock_path.open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise BenchmarkError("Another benchmark is already running") from None
            record = run_experiment(config)
    except BenchmarkError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2

    print(f"\nRun {record['run_id']}: {record['status'].upper()}")
    if record["failure_reason"]:
        print(f"Reason: {record['failure_reason']}")
    for key in (
        "request_count", "requests_per_second", "average_response_time_ms",
        "p95_response_time_ms", "error_rate_percent",
        "cpu_utilization_percent", "memory_utilization_mb",
    ):
        if record.get(key) is not None:
            print(f"  {key}: {round(record[key], 2)}")
    metadata = config.results_dir / "metadata" / f"{record['run_id']}.json"
    print(f"Metadata: {metadata}")
    return 0 if record["status"] == "completed" else 1


if __name__ == "__main__":
    sys.exit(main())
