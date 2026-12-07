# Load testing and benchmarking

## 1. Objectives

Measure how the InsureRAG query path (`POST /api/v1/query`) behaves under
concurrent load, and how the number of **Gateway** replicas affects it:

- requests per second (RPS), average and P95 response time, error rate;
- CPU and memory use;
- the difference between a simulated LLM and the real Groq path.

Two experiment types are kept strictly separate:

| Experiment | `LLM_MODE` (Generation) | Results folder | What it measures |
|---|---|---|---|
| A. Infrastructure | `mock` | `load-testing/results/mock/` | Gateway → Generation overhead, no external calls |
| B. End to end | `real` | `load-testing/results/real/` | The same path including Groq latency and token use |

**Current limit:** both experiments run with `PIPELINE_MODE=mock`. The
embedding and retrieval services are not implemented yet
(`services/embedding` and `services/retrieval` are empty), so
`PIPELINE_MODE=real` cannot run. Retrieval is simulated by
`services/gateway/mock_data.py`, and **no result here measures real embedding
or vector search**. Once those services exist, pass `--pipeline-mode real`.

## 2. Test environment

Detected on the machine that produced the results below. Every run also saves
its own copy under `host` in its metadata.

| Item | Value |
|---|---|
| OS | Ubuntu 26.04.1 LTS, kernel 7.0.0-30 |
| CPU | AMD Ryzen 5 7430U, 12 logical CPUs (CPU only) |
| RAM / swap | 6.7 GiB usable / 4 GiB |

The load generator, the Kind cluster and the Compose stack all share this one
machine.

### Software versions

| Component | Version |
|---|---|
| Python (host and containers) | 3.12.16 |
| uv | 0.13.13 on the host, 0.13.12 in the Dockerfiles |
| FastAPI / Uvicorn / httpx | 0.165.1 / 0.55.0 / 0.29.0 |
| Groq SDK | 1.7.0 (model `openai/gpt-oss-20b`) |
| Locust | 2.48.0 |
| pytest / Ruff | 9.2.0 / 0.17.6 |
| Docker / Compose | 29.9.0 / v5.6.0 |
| Kind | v0.33.0 |
| Kubernetes server / kubectl | v1.37.0 / v1.35.11 |
| Metrics Server | v0.9.1 |
| Prometheus | 3.16.0 |

kubectl 1.35 against a 1.37 server prints a version-skew warning.

### Container images

| Image | ID |
|---|---|
| `insurerag/gateway:dev` (Kubernetes) | `sha256:72282c778464` |
| `insurerag/generation:dev` (Kubernetes) | `sha256:3ca478553ac0` |
| `insurerag-gateway:latest` (Compose) | `sha256:e6ed04a0f61d` |
| `insurerag-generation:latest` (Compose) | `sha256:1ecc9df7133b` |
| `prom/prometheus:latest` | `sha256:e04987641b57` |

The `:dev` and `:latest` tags move when images are rebuilt. Each run's
metadata records the image IDs it used. For Kubernetes runs these are the
containerd digests inside Kind (`sha256:9b8d4c947737` Gateway,
`sha256:0148d98bf472` Generation), which differ from the Docker IDs above.

## 3. Starting the services

Install the load-testing dependency once:

```bash
uv sync --group benchmark
```

### Docker Compose

```bash
docker compose -f docker-compose.yml -f docker-compose.application.yml up -d
```

Gateway `:8000`, Generation `:8004`, Prometheus `:9090`.

Compose takes `LLM_MODE` from your shell or `.env`. If `.env` says
`LLM_MODE=real`, Generation calls Groq. To switch only Generation to mock,
without editing `.env`:

```bash
LLM_MODE=mock docker compose -f docker-compose.yml -f docker-compose.application.yml \
  up -d --no-deps generation
```

Run the same command without `LLM_MODE=mock` to return to the `.env` value.

### Kubernetes (Kind)

For a new cluster:

```bash
kind create cluster --name insurerag-dev --config infrastructure/kubernetes/kind-config.yaml
docker build -t insurerag/gateway:dev -f services/gateway/Dockerfile .
docker build -t insurerag/generation:dev -f services/generation/Dockerfile .
kind load docker-image insurerag/gateway:dev insurerag/generation:dev --name insurerag-dev
kubectl apply -f infrastructure/kubernetes/namespace.yaml
kubectl apply -f infrastructure/kubernetes/deployments/ -f infrastructure/kubernetes/services/
```

CPU/memory sampling also needs
[Metrics Server](https://github.com/kubernetes-sigs/metrics-server). It is
installed on the current cluster but is not part of this repository's
manifests; on Kind it usually needs the `--kubelet-insecure-tls` argument.

Generation is configured for `LLM_MODE=mock` in its manifest. The Gateway
needs `GENERATION_URL=http://generation:8000` (Kubernetes Service DNS); without
it the code defaults to `http://localhost:8004` and the pods never become ready.

### Switching Kubernetes to the real LLM

This copies only the API key from `.env` into a Secret, without printing it:

```bash
grep '^GROQ_API_KEY=' .env | kubectl create secret generic groq-credentials \
  -n insurerag --from-env-file=/dev/stdin
kubectl set env deployment/generation -n insurerag --from=secret/groq-credentials
kubectl set env deployment/generation -n insurerag LLM_MODE=real
kubectl rollout status deployment/generation -n insurerag
```

Switch back:

```bash
kubectl set env deployment/generation -n insurerag LLM_MODE=mock GROQ_API_KEY-
kubectl rollout status deployment/generation -n insurerag
```

(`.env` values must be unquoted, otherwise the quotes become part of the key.)

## 4. Checking readiness

```bash
# Compose
curl http://localhost:8000/health/ready    # {"status":"ready","pipeline_mode":"mock"}
curl http://localhost:8004/health/ready    # {"status":"ready","mode":"mock"|"real"}

# Kubernetes
kubectl get deployment,pods -n insurerag
NODE_IP=$(kubectl get nodes -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}')
curl http://$NODE_IP:30080/health/ready
kubectl get --raw /api/v1/namespaces/insurerag/services/generation:8000/proxy/health/ready
```

Use the NodePort (`<node IP>:30080`), **not** `kubectl port-forward`.
Port-forwarding sends all traffic to a single pod, so replica counts would have
no effect. (A node IP is reachable directly from a Linux host.)

## 5. Running Locust by hand

```bash
uv run --group benchmark locust -f load-testing/locustfile.py \
  --host http://localhost:8000 --headless -u 1 -r 1 --run-time 60s
```

Omit `--headless -u -r --run-time` for the web UI at `http://localhost:8089`.

Each simulated user sends one of eight insurance questions (one deliberately
off-topic), then waits 1–3 s. A request fails on a non-200 status, invalid
JSON or missing response fields. An **abstention is a success**: it is correct
RAG behaviour.

## 6. Using the benchmark runner

`scripts/run_benchmarks.py` runs exactly **one** experiment per invocation.

### Safe default: 1 user, 1 replica, 60 s, mock, Kubernetes

The repository's HorizontalPodAutoscaler (`gateway-hpa`) would change the
replica count during an experiment, so remove it first and restore it after:

```bash
kubectl delete hpa gateway-hpa -n insurerag
uv run --group benchmark python scripts/run_benchmarks.py
kubectl apply -f infrastructure/kubernetes/autoscaling/gateway-hpa.yaml
```

### Options

| Option | Default | Meaning |
|---|---|---|
| `--users` | 1 | Concurrent users (above 10 needs `--allow-high-load`) |
| `--replicas` | 1 | Gateway replicas that must be ready |
| `--duration` | 60 | Seconds |
| `--spawn-rate` | 1 | Users started per second |
| `--mode` | `mock` | LLM mode Generation must **already** be running |
| `--pipeline-mode` | `mock` | `PIPELINE_MODE` the Gateway must already be running |
| `--deployment` | `kubernetes` | or `compose` (1 replica only) |
| `--url` | discovered | Gateway URL |
| `--scale` | off | Allow the runner to `kubectl scale` the Gateway |
| `--allow-hpa` | off | Run with the HPA present; replica changes invalidate the run |
| `--min-wait`, `--max-wait` | 1, 3 | Pause between a user's requests (s) |
| `--keepalive` / `--no-keepalive` | off on Kubernetes, on for Compose | Connection reuse |
| `--results-dir` | `load-testing/results` | Use another folder for throwaway tests |

Run `--help` for the rest (namespace, kube context, Compose project,
Prometheus URL, sample interval, rollout timeout).

The runner **never** changes the LLM mode or reads `.env`. It checks the live
services and refuses to run if they do not match what you asked for.

### What happens in a run

1. Check the replica count (scaling only with `--scale`, then wait for the rollout).
2. Check Gateway readiness, `PIPELINE_MODE` and Generation's `LLM_MODE`.
3. Send one real query as a preflight (in real mode, one Groq call).
4. Snapshot `/metrics`, run headless Locust, sample CPU/memory, snapshot again.
5. Save the results with a status:

| Status | Meaning |
|---|---|
| `completed` | Valid measurement (check `error_rate_percent`) |
| `invalid` | Data saved but untrustworthy: pods restarted or changed, wrong LLM mode, or traffic went somewhere else. Do not report it. |
| `failed` | The experiment could not run; see `failure_reason` |
| `interrupted` | Stopped with Ctrl+C |

In a failed run, `llm_mode` is the mode that was *requested* and
`llm_mode_verified` is `false`.

## 7. Changing replica counts

Either let the runner do it with `--scale`, or manually:

```bash
kubectl scale deployment gateway --replicas=2 -n insurerag
kubectl rollout status deployment/gateway -n insurerag
kubectl get pods -n insurerag
kubectl get deployment gateway -n insurerag
```

The runner leaves the Gateway at the last requested count. Return it with
`--replicas=1`.

> **Only the Gateway is scaled.** Generation stays at 1 replica. These
> experiments measure Gateway scaling, not horizontal scaling of the whole RAG
> pipeline.

## 8. Benchmark matrix

| Concurrent users | 1 replica | 2 replicas | 4 replicas | Suitable for this laptop? |
|---|---|---|---|---|
| 1 | A | B | C | A, B yes; C with care |
| 10 | D | E | F | D, E yes; F with care |
| 25 | G | H | I | Not reliably |
| 50 | J | K | L | Not reliably |
| 100 | M | N | O | No; use stronger hardware |

The 25–100 user cells may give unreliable numbers here: the host is already
swapping at idle, and Locust competes with the services for the same CPU and
RAM. Run them on a machine with more memory, ideally with the load generator
on a separate host.

Remove the HPA first (section 6), run **one command at a time**, and restore
the HPA afterwards. Use the same duration and wait times across the matrix.

```bash
run() { uv run --group benchmark python scripts/run_benchmarks.py --scale --duration 60 --mode mock "$@"; }

run --replicas 1 --users 1   --spawn-rate 1                      # A
run --replicas 2 --users 1   --spawn-rate 1                      # B
run --replicas 4 --users 1   --spawn-rate 1                      # C
run --replicas 1 --users 10  --spawn-rate 2                      # D
run --replicas 2 --users 10  --spawn-rate 2                      # E
run --replicas 4 --users 10  --spawn-rate 2                      # F
run --replicas 1 --users 25  --spawn-rate 5  --allow-high-load   # G
run --replicas 2 --users 25  --spawn-rate 5  --allow-high-load   # H
run --replicas 4 --users 25  --spawn-rate 5  --allow-high-load   # I
run --replicas 1 --users 50  --spawn-rate 5  --allow-high-load   # J
run --replicas 2 --users 50  --spawn-rate 5  --allow-high-load   # K
run --replicas 4 --users 50  --spawn-rate 5  --allow-high-load   # L
run --replicas 1 --users 100 --spawn-rate 10 --allow-high-load   # M
run --replicas 2 --users 100 --spawn-rate 10 --allow-high-load   # N
run --replicas 4 --users 100 --spawn-rate 10 --allow-high-load   # O
```

### Real LLM experiments

Switch Generation to real (section 3), then use the same commands with
`--mode real`. A later `--mode` overrides the one inside `run`:

```bash
run --mode real --replicas 1 --users 1  --spawn-rate 1
run --mode real --replicas 1 --users 10 --spawn-rate 2 --min-wait 10 --max-wait 20
```

Groq limits requests and tokens per minute according to your account. Rate
limiting appears as HTTP 503 failures, and then the run measures the quota
rather than your system. Check your limits before raising users, use longer
waits, and compare real runs only with runs that used the same waits. Running
the large real-mode cells is not recommended.

### Without Kubernetes

```bash
uv run --group benchmark python scripts/run_benchmarks.py --deployment compose --users 1
```

(Needs Compose Generation in mock mode, see section 3.)

## 9. Results

### Mock LLM, Kubernetes, 60 s, 1–3 s wait, new connection per request

Measured on 2026-12-07 on the hardware above. The host had under 900 MiB of
free memory and essentially no free swap during these runs. Blank cells have
**not been measured**.

| Users | Gateway replicas | Requests | RPS | Avg (ms) | P95 (ms) | Error % | Gateway CPU % | Gateway memory (MiB) |
|---|---|---|---|---|---|---|---|---|
| 1 | 1 | 29 | 0.49 | 5.9 | 8 | 0 | 0.31 | 52 |
| 1 | 2 | 28 | 0.48 | 5.9 | 7 | 0 | 0.46 | 108 |
| 1 | 4 | | | | | | | |
| 10 | 1 | 297 | 4.98 | 5.8 | 7 | 0 | 1.72 | 51 |
| 10 | 2 | 304 | 5.11 | 5.7 | 7 | 0 | 1.92 | 109 |
| 10 | 4 | | | | | | | |
| 25 | 1 | | | | | | | |
| 25 | 2 | | | | | | | |
| 25 | 4 | | | | | | | |
| 50 | 1 | | | | | | | |
| 50 | 2 | | | | | | | |
| 50 | 4 | | | | | | | |
| 100 | 1 | | | | | | | |
| 100 | 2 | | | | | | | |
| 100 | 4 | | | | | | | |

With 2 replicas the requests were split 13/15 (1 user) and 153/151 (10 users),
so load balancing worked. The second replica made **no measurable
difference**, which is expected: the Gateway used under 2 % of one core, so
there was no bottleneck to remove. It only doubled memory use.

### Real LLM

| Users | Gateway replicas | Requests | RPS | Avg (ms) | P95 (ms) | Error % | Gateway CPU % | Gateway memory (MiB) |
|---|---|---|---|---|---|---|---|---|
| 1 | 1 | | | | | | | |
| 10 | 1 | | | | | | | |

No real-LLM run has been made with the benchmark runner.

### Earlier manual run

`load-testing/results/replica1_users10_*.csv` predates the runner and is kept
unchanged: 20 requests, average 1531 ms, P95 5792 ms, no failures. Prometheus
history for that time window shows only `mode="real"` generation requests, so
it was a **real Groq** run on Docker Compose (`PIPELINE_MODE=mock`). It has no
metadata or resource data; do not compare it directly with the table above.

## 10. Where results are stored

```text
load-testing/results/
├── mock/ | real/
│   ├── replica<R>_users<U>_<deployment>_<run_id>_stats.csv          Locust summary
│   ├── ..._stats_history.csv                                        Locust time series
│   ├── ..._failures.csv, ..._exceptions.csv
│   ├── ..._metrics.json     metric deltas, CPU/memory samples, Prometheus queries
│   └── ..._locust.log       (ignored by git)
└── metadata/
    ├── <run_id>.json        one record per run
    └── benchmark_runs.jsonl all runs, one JSON object per line
```

Every file name contains a unique run ID, so earlier results are not
overwritten. Failed runs are recorded too.

List all runs:

```bash
uv run python -c '
import json
for line in open("load-testing/results/metadata/benchmark_runs.jsonl"):
    r = json.loads(line)
    print(r["run_id"], r["status"], r["llm_mode"], r["gateway_replicas"], r["users"],
          r["requests_per_second"], r["average_response_time_ms"],
          r["p95_response_time_ms"], r["error_rate_percent"])
'
```

## 11. How CPU and memory are collected

| Metadata field | Source |
|---|---|
| `cpu_utilization_percent` | Increase of each Gateway's `process_cpu_seconds_total` over the run ÷ elapsed time, summed over replicas. 100 = one full core. |
| `generation_cpu_utilization_percent` | The same for Generation |
| `memory_utilization_mb` | Mean of samples, summed over Gateway replicas: `kubectl top` (Kubernetes) or `docker stats` (Compose), in MiB. `memory_source` says if the process-memory fallback was used. |

- Kubernetes values come from each pod's `/metrics`, read through the API
  server. The Prometheus in Compose does **not** scrape the cluster.
- For Compose runs the runner also queries Prometheus; see `prometheus` in
  `_metrics.json`.
- `kubectl top` CPU lags by tens of seconds and can include pod start-up, so it
  is saved for reference but not used as the headline CPU figure.
- Each Gateway pod is limited to 300m CPU (30 % of a core) and 256 MiB.
- If sampling fails, the reason is written to `notes`; no value is invented.

## 12. Interpreting results

- **RPS** is set mostly by the load model. Each user waits for a reply and then
  pauses ~2 s, so mock-mode RPS ≈ users ÷ 2. Equal RPS across replica counts
  does not mean replicas are useless; it means the system was not saturated.
- To look for saturation, shorten the pause (for example `--min-wait 0
  --max-wait 0`), increase it step by step, and watch for P95 and errors to rise
  and Gateway CPU to approach 30 % per replica. This is much heavier load.
- **P95** from ~30 requests (1 user) rests on one or two samples. Use longer
  runs and repeat each cell at least three times before drawing conclusions.
- Compare average/P95 between mock and real to see how much latency is Groq's.
  `llm_input_tokens` and `llm_output_tokens` give token use.
- Statistics include the ramp-up period.

## 13. Known limitations

- Retrieval and embedding are simulated (section 1).
- In `PIPELINE_MODE=mock` the response field `simulated` is always `true`, even
  with a real LLM. The runner identifies the LLM mode from Generation's
  readiness endpoint, its metrics, and the `[SIMULATED RESPONSE]` prefix.
- Only the Gateway is scaled. All replicas share one Kind node, so adding
  replicas adds no hardware.
- Kubernetes balances per connection. The runner opens a new connection per
  request on Kubernetes so replicas receive traffic; this adds a small TCP
  set-up cost. Keep the setting identical across compared runs.
- On a swapping host, latency is noisier and `docker stats` can report much
  less memory than the process really uses, because swapped pages are excluded.
- Prometheus latency quantiles are meaningless below 100 ms (the smallest
  histogram bucket). Use the Locust figures.
- The runner assumes no other traffic hits the services during a run.

## 14. Reproducing an experiment

1. Check out the commit in the run's `git_commit` (if
   `git_uncommitted_changes` is `true`, that commit alone is not the exact code).
2. `uv sync --group benchmark`, rebuild and load the images (section 3).
3. Set the LLM mode; remove the HPA.
4. Run the runner with the values in the record's `settings`.
5. Close other heavy programs, and repeat several times.
6. Restore the HPA and replica count.
