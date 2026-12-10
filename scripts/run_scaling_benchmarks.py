"""Load test the Compose deployment at several replica and user counts.

Starts the stack with docker-compose.scale.yml (load balancer on :8080), runs
Locust for each combination and records latency, throughput, errors, CPU,
memory and how requests were spread over the replicas.

    uv run --group benchmark python scripts/run_scaling_benchmarks.py infrastructure
    uv run --group benchmark python scripts/run_scaling_benchmarks.py real
    uv run --group benchmark python scripts/run_scaling_benchmarks.py report

infrastructure: real embedding, retrieval and Qdrant; the LLM is simulated.
real: the complete pipeline, kept small because of the LLM rate limit.
The two are never mixed in one table. Finished runs are skipped on rerun.
Afterwards the normal deployment is restored.
"""

import argparse
import csv
import io
import json
import math
import os
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from run_benchmarks import host_info, parse_memory_mib, read_locust_stats

OUTPUT = ROOT / "docs/experiments/load_testing"
BASE_FILES = [
    "docker-compose.application.yml",
    "docker-compose.data.yml",
    "docker-compose.monitoring.yml",
]
SCALED = ("gateway", "query-embedding", "retrieval", "generation")
GATEWAY = "http://localhost:8080"
STATS = "http://localhost:8404/stats;csv"
PROMETHEUS = "http://localhost:9090"
# Resident memory one extra replica of each scaled service needs, in MiB.
REPLICA_MIB = 600
MODES = {
    "infrastructure": {
        "llm_mode": "mock", "users": [1, 10, 25, 50, 100], "replicas": [1, 2, 4],
        "duration": 45, "min_wait": 1.0, "max_wait": 3.0,
    },
    # About 2.5 answers a minute fit in the provider's token limit.
    "real": {
        "llm_mode": "real", "users": [1, 3], "replicas": [1],
        "duration": 120, "min_wait": 30.0, "max_wait": 40.0,
    },
}


def compose(*args, env=None, scale=True):
    files = BASE_FILES + (["docker-compose.scale.yml"] if scale else [])
    command = ["docker", "compose"]
    for name in files:
        command += ["-f", name]
    return subprocess.run(
        command + list(args), cwd=ROOT, env={**os.environ, **(env or {})},
        capture_output=True, text=True, check=False,
    )


def available_memory_mib():
    """Memory that can be used without swapping out something else."""
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) // 1024
    return 0


def balancer_rows():
    text = httpx.get(STATS, timeout=5).text.lstrip("# ")
    return [
        row for row in csv.DictReader(io.StringIO(text))
        if row["pxname"] in SCALED and row["svname"] not in ("FRONTEND", "BACKEND")
    ]


def requests_by_replica():
    return {
        (row["pxname"], row["svname"]): int(row["stot"] or 0)
        for row in balancer_rows()
    }


def wait_for_replicas(replicas, timeout=300):
    """Block until every backend has the expected number of healthy servers."""
    end = time.time() + timeout
    while time.time() < end:
        try:
            up = dict.fromkeys(SCALED, 0)
            for row in balancer_rows():
                up[row["pxname"]] += row["status"].startswith("UP")
            ready = httpx.get(f"{GATEWAY}/health/ready", timeout=5)
            if ready.status_code == 200 and all(n == replicas for n in up.values()):
                return up
        except httpx.HTTPError:
            pass
        time.sleep(3)
    raise RuntimeError(f"replicas not healthy after {timeout}s: {up}")


def deploy(replicas, llm_mode):
    env = {
        "PIPELINE_MODE": "real", "LLM_MODE": llm_mode,
        **{f"{s.upper().replace('-', '_')}_REPLICAS": str(replicas) for s in SCALED},
    }
    result = compose("up", "-d", "--no-build", env=env)
    if result.returncode:
        raise RuntimeError(result.stderr[-1500:])
    return wait_for_replicas(replicas)


class Sampler(threading.Thread):
    """Total CPU and memory of each service, sampled while load runs."""

    def __init__(self):
        super().__init__(daemon=True)
        self.stop = threading.Event()
        self.samples = []

    def run(self):
        while not self.stop.is_set():
            out = subprocess.run(
                ["docker", "stats", "--no-stream", "--format", "{{json .}}"],
                capture_output=True, text=True, check=False,
            ).stdout
            totals = {}
            for line in out.splitlines():
                row = json.loads(line)
                if not row["Name"].startswith("insurerag-"):
                    continue
                service = row["Name"][len("insurerag-"):].rsplit("-", 1)[0]
                cpu, memory = totals.get(service, (0.0, 0.0))
                totals[service] = (
                    cpu + float(row["CPUPerc"].rstrip("%")),
                    memory + parse_memory_mib(row["MemUsage"].split("/")[0].strip()),
                )
            self.samples.append(totals)
            self.stop.wait(2)

    def summary(self):
        result = {}
        for service in sorted({s for sample in self.samples for s in sample}):
            values = [s[service] for s in self.samples if service in s]
            result[service] = {
                "cpu_percent_mean": round(sum(v[0] for v in values) / len(values), 1),
                "memory_mib_max": round(max(v[1] for v in values), 1),
            }
        return result


def service_latency_ms(window):
    """Mean time spent inside each service during the run, from Prometheus."""
    result = {}
    for name, metric in (
        ("query-embedding", "rag_embedding_duration_seconds"),
        ("retrieval", "rag_retrieval_duration_seconds"),
        ("generation", "rag_generation_duration_seconds"),
    ):
        query = (f"1000 * sum(increase({metric}_sum[{window}s])) / "
                 f"sum(increase({metric}_count[{window}s]))")
        data = httpx.get(f"{PROMETHEUS}/api/v1/query", params={"query": query},
                         timeout=10).json()["data"]["result"]
        value = float(data[0]["value"][1]) if data else float("nan")
        result[name] = None if math.isnan(value) else round(value, 1)
    return result


def run_locust(mode, users, settings, prefix):
    env = {
        **os.environ,
        "BENCHMARK_EXPECTED_LLM_MODE": settings["llm_mode"],
        "BENCHMARK_MIN_WAIT": str(settings["min_wait"]),
        "BENCHMARK_MAX_WAIT": str(settings["max_wait"]),
        "BENCHMARK_QUESTIONS_FILE": str(
            ROOT / "datasets/evaluation/evaluation_dataset.jsonl"),
    }
    command = [
        sys.executable, "-m", "locust", "-f", "load-testing/locustfile.py",
        "--headless", "--users", str(users),
        "--spawn-rate", str(max(1, users // 5)),
        "--run-time", f"{settings['duration']}s", "--stop-timeout", "30",
        "--host", GATEWAY, "--csv", str(prefix), "--only-summary",
        "--loglevel", "WARNING",
    ]
    with Path(f"{prefix}.log").open("w") as log:
        subprocess.run(command, cwd=ROOT, env=env, stdout=log,
                       stderr=subprocess.STDOUT, check=False)
    stats = read_locust_stats(prefix)
    with Path(f"{prefix}_stats.csv").open() as handle:
        total = next(r for r in csv.DictReader(handle) if r["Name"] == "Aggregated")
    stats["p99_response_time_ms"] = float(total["99%"])
    return stats


def run(mode, users_list, replicas_list, duration):
    settings = dict(MODES[mode])
    if duration:
        settings["duration"] = duration
    raw = OUTPUT / mode / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    results_path = OUTPUT / mode / "results.json"
    results = (json.loads(results_path.read_text())
               if results_path.exists() else {"runs": []})
    done = {(r["replicas"], r["users"]) for r in results["runs"]
            if r["status"] == "executed"}
    results["host"] = host_info()
    results["settings"] = settings

    def save(record):
        results["runs"] = [
            r for r in results["runs"]
            if (r["replicas"], r["users"]) != (record["replicas"], record["users"])
        ] + [record]
        results_path.write_text(json.dumps(results, indent=2) + "\n")

    try:
        for replicas in replicas_list or settings["replicas"]:
            todo = [u for u in users_list or settings["users"]
                    if (replicas, u) not in done]
            if not todo:
                continue
            running = max(1, len(compose("ps", "-q", "query-embedding")
                                 .stdout.split()))
            needed = max(0, replicas - running) * REPLICA_MIB
            if needed > available_memory_mib():
                reason = (f"not enough memory: needs about {needed} MiB more, "
                          f"{available_memory_mib()} MiB available")
                for users in todo:
                    save({"replicas": replicas, "users": users,
                          "status": "not_executed", "reason": reason})
                print(f"replicas={replicas}: {reason}", flush=True)
                continue
            deploy(replicas, settings["llm_mode"])
            time.sleep(10)
            for users in todo:
                prefix = raw / f"replicas{replicas}_users{users}"
                before = requests_by_replica()
                sampler = Sampler()
                sampler.start()
                start = time.time()
                stats = run_locust(mode, users, settings, prefix)
                elapsed = time.time() - start
                sampler.stop.set()
                sampler.join(timeout=30)
                # Let Prometheus scrape the last requests.
                time.sleep(16)
                after = requests_by_replica()
                spread = {}
                for (service, server), total in after.items():
                    count = total - before.get((service, server), 0)
                    if count:
                        spread.setdefault(service, {})[server] = count
                save({
                    "replicas": replicas, "users": users, "status": "executed",
                    "finished_at": datetime.now(UTC).isoformat(),
                    "elapsed_s": round(elapsed, 1), **stats,
                    "requests_by_replica": spread,
                    "resources": sampler.summary(),
                    "service_latency_ms": service_latency_ms(int(elapsed) + 16),
                })
                print(f"replicas={replicas} users={users} "
                      f"rps={stats['requests_per_second']:.2f} "
                      f"p95={stats['p95_response_time_ms']} "
                      f"errors={stats['error_rate_percent']:.1f}%", flush=True)
    finally:
        restore()


def restore():
    """Back to one replica of everything with the usual host ports."""
    compose("rm", "-sf", "lb")
    result = compose("up", "-d", "--no-build", scale=False)
    print("normal deployment restored" if not result.returncode
          else result.stderr[-1000:], flush=True)


COLUMNS = (
    ("request_count", "requests"), ("failure_count", "failed"),
    ("requests_per_second", "req/s"), ("average_response_time_ms", "avg ms"),
    ("median_response_time_ms", "p50 ms"), ("p95_response_time_ms", "p95 ms"),
    ("p99_response_time_ms", "p99 ms"), ("error_rate_percent", "error %"),
)


def line_chart(path, title, series, y_label):
    """One line per replica count, as plain SVG."""
    width, height, left, bottom = 640, 380, 70, 60
    colours = ["#2a6f97", "#e0a458", "#a44a3f"]
    users = sorted({x for points in series.values() for x, _ in points})
    top = max((y for points in series.values() for _, y in points), default=1) * 1.15

    def x_of(u):
        return left + (width - left - 30) * users.index(u) / max(1, len(users) - 1)

    def y_of(v):
        return height - bottom - (height - bottom - 40) * v / (top or 1)

    parts = [
        (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        'font-family="sans-serif" font-size="12">'),
        f'<rect width="{width}" height="{height}" fill="white"/>',
        f'<text x="{left}" y="20" font-size="15">{title}</text>',
    ]
    for i in range(5):
        value = top * i / 4
        parts.append(
            f'<line x1="{left}" y1="{y_of(value)}" x2="{width - 30}" '
            f'y2="{y_of(value)}" stroke="#ddd"/><text x="{left - 8}" '
            f'y="{y_of(value) + 4}" text-anchor="end">{value:.0f}</text>')
    for u in users:
        parts.append(f'<text x="{x_of(u)}" y="{height - bottom + 18}" '
                     f'text-anchor="middle">{u}</text>')
    parts.append(f'<text x="{width / 2}" y="{height - 24}" text-anchor="middle">'
                 f'concurrent users</text><text x="14" y="{height / 2}" '
                 f'transform="rotate(-90 14 {height / 2})" text-anchor="middle">'
                 f'{y_label}</text>')
    for i, (name, points) in enumerate(sorted(series.items())):
        colour = colours[i % len(colours)]
        points = sorted(points)
        path_text = " ".join(f"{x_of(u)},{y_of(v)}" for u, v in points)
        parts.append(f'<polyline points="{path_text}" fill="none" stroke="{colour}" '
                     'stroke-width="2"/>')
        parts += [f'<circle cx="{x_of(u)}" cy="{y_of(v)}" r="3" fill="{colour}"/>'
                  for u, v in points]
        x = left + i * 140
        parts.append(f'<rect x="{x}" y="{height - 14}" width="12" height="10" '
                     f'fill="{colour}"/><text x="{x + 17}" y="{height - 5}">{name}</text>')
    path.write_text("".join(parts) + "</svg>\n")


def report():
    lines = ["# Load test tables", ""]
    for mode, title in (
        ("infrastructure", "Infrastructure test (LLM simulated)"),
        ("real", "Real pipeline test (real LLM)"),
    ):
        path = OUTPUT / mode / "results.json"
        if not path.exists():
            continue
        data = json.loads(path.read_text())
        runs = sorted(data["runs"], key=lambda r: (r["replicas"], r["users"]))
        executed = [r for r in runs if r["status"] == "executed"]
        with (OUTPUT / mode / "summary.csv").open("w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["replicas", "users", "status",
                             *[c for c, _ in COLUMNS]])
            for r in runs:
                writer.writerow([r["replicas"], r["users"], r["status"],
                                 *[r.get(c, "") for c, _ in COLUMNS]])
        lines += [f"## {title}", "",
                  (f"Run length {data['settings']['duration']} s, wait "
                  f"{data['settings']['min_wait']:.0f}-"
                  f"{data['settings']['max_wait']:.0f} s between requests."), "",
                  "| replicas | users | " + " | ".join(n for _, n in COLUMNS) + " |",
                  "|---:|---:|" + "---:|" * len(COLUMNS)]
        for r in runs:
            if r["status"] != "executed":
                lines.append(f"| {r['replicas']} | {r['users']} | not executed: "
                             f"{r['reason']} |")
                continue
            cells = [f"{r[c]:.2f}" if c == "requests_per_second"
                     else f"{r[c]:.0f}" for c, _ in COLUMNS]
            lines.append(f"| {r['replicas']} | {r['users']} | "
                         + " | ".join(cells) + " |")
        lines += ["", ("### CPU (mean %, summed over replicas), peak memory (MiB) "
                  "and mean time in service (ms)"), "",
                  ("| replicas | users | gateway | query-embedding | retrieval | "
                  "generation | qdrant | embed ms | retrieve ms | generate ms |"),
                  "|---:|---:|" + "---:|" * 8]
        for r in executed:
            cells = []
            for service in (*SCALED, "qdrant"):
                use = r["resources"].get(service)
                cells.append("–" if not use else
                             f"{use['cpu_percent_mean']:.0f}% / "
                             f"{use['memory_mib_max']:.0f}")
            cells += ["–" if v is None else f"{v:.0f}" for v in
                      r["service_latency_ms"].values()]
            lines.append(f"| {r['replicas']} | {r['users']} | " + " | ".join(cells)
                         + " |")
        lines += ["", "### Requests received by each replica", "",
                  "| replicas | users | " + " | ".join(SCALED) + " |",
                  "|---:|---:|" + "---|" * len(SCALED)]
        for r in executed:
            cells = [
                " / ".join(str(v) for v in r["requests_by_replica"].get(s, {}).values())
                or "–" for s in SCALED
            ]
            lines.append(f"| {r['replicas']} | {r['users']} | " + " | ".join(cells)
                         + " |")
        lines.append("")
        if mode == "infrastructure" and executed:
            for key, name, label in (
                ("requests_per_second", "throughput", "requests per second"),
                ("p95_response_time_ms", "p95_latency", "p95 latency (ms)"),
            ):
                series = {}
                for r in executed:
                    series.setdefault(f"{r['replicas']} replica(s)", []).append(
                        (r["users"], r[key]))
                line_chart(OUTPUT / f"{name}.svg",
                           f"{label} by users (LLM simulated)", series, label)
                lines += [f"![{name}]({name}.svg)", ""]
    (OUTPUT / "tables.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("action", choices=[*MODES, "report", "restore"])
    parser.add_argument("--users", type=int, nargs="+")
    parser.add_argument("--replicas", type=int, nargs="+")
    parser.add_argument("--duration", type=int)
    args = parser.parse_args()
    if args.action == "report":
        report()
    elif args.action == "restore":
        restore()
    else:
        run(args.action, args.users, args.replicas, args.duration)
