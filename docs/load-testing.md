# Load balancing and load testing

## 1. Load-balanced deployment

`docker-compose.scale.yml` adds HAProxy in front of the four stateless services.

```bash
QUERY_EMBEDDING_REPLICAS=2 RETRIEVAL_REPLICAS=2 docker compose \
  -f docker-compose.application.yml -f docker-compose.data.yml \
  -f docker-compose.monitoring.yml -f docker-compose.scale.yml up -d
```

- Application: <http://localhost:8080> · balancer statistics:
  <http://localhost:8404/stats>
- Replica counts: `GATEWAY_REPLICAS`, `QUERY_EMBEDDING_REPLICAS`,
  `RETRIEVAL_REPLICAS`, `GENERATION_REPLICAS`.
- Round robin over replicas found through Docker DNS; unhealthy replicas get no
  traffic; only failed connections are retried.
- The scaled services publish no host ports, so there are no port conflicts.
- Qdrant and ingestion are not replicated.

Return to the normal deployment with `docker compose up -d` after removing the
balancer:

```bash
uv run --group benchmark python scripts/run_scaling_benchmarks.py restore
```

## 2. Method

Tool: Locust (`load-testing/locustfile.py`), driven by
`scripts/run_scaling_benchmarks.py`. Questions: the 50 evaluation questions.

| | Infrastructure test | Real pipeline test |
|---|---|---|
| LLM | **simulated** | real (`openai/gpt-oss-20b`) |
| Real components | gateway, embedding, retrieval, Qdrant, balancer | all |
| Users | 1, 10, 25, 50, 100 | 1, 3 |
| Replicas of each stateless service | 1, 2, 4 | 1 |
| Run length, wait between requests | 45 s, 1–3 s | 120 s, 30–40 s |
| Status | **executed** | **not executed** |

The simulated LLM answers in under 1 ms, so the first column says nothing about
answer quality or real response time.

Real pipeline test: not executed because the provider's daily token limit
(200,000) was used up by the evaluation. To run it:
`uv run --group benchmark python scripts/run_scaling_benchmarks.py real`.
The only real-LLM latency figures are from the evaluation's sequential,
single-user requests (see the
[evaluation summary](experiments/rag_evaluation/summary.md)); they are not a
load test.

Test machine: one laptop, 12 CPUs, 6.7 GiB RAM, which also ran Locust, the
monitoring stack and an unrelated local Kubernetes node (about 0.8 GiB).

## 3. Results (simulated LLM)

Full tables, CPU, memory, per-service time and requests per replica:
[tables.md](experiments/load_testing/tables.md). Raw Locust output:
`experiments/load_testing/infrastructure/`.

All 15 combinations ran; **no request failed**.

| users | req/s 1 / 2 / 4 replicas | p95 ms 1 / 2 / 4 replicas | p99 ms 1 / 2 / 4 replicas |
|---:|---|---|---|
| 1 | 0.50 / 0.48 / 0.52 | 190 / 190 / 270 | 197 / 210 / 440 |
| 10 | 4.7 / 4.7 / 4.6 | 200 / 200 / 200 | 210 / 220 / 210 |
| 25 | 11.3 / 11.2 / 11.7 | 300 / 240 / 220 | 380 / 280 / 290 |
| 50 | 21.0 / 22.2 / 22.0 | 840 / 360 / 370 | 960 / 450 / 490 |
| 100 | 23.9 / 33.4 / 33.5 | 3000 / 1400 / 3000 | 3700 / 1600 / 6600 |

![Throughput](experiments/load_testing/throughput.svg)
![P95 latency](experiments/load_testing/p95_latency.svg)

### Load distribution

With 2 and 4 replicas each replica of a service received the same number of
requests to within one or two. The per-service counts also include the readiness
probes, which pass through the balancer, so they are slightly above the number
of user requests.

### Bottleneck: query embedding

- With one replica, throughput stops rising between 50 and 100 users (21.0 →
  23.9 req/s) while mean time in Query Embedding grows from 177 ms to 1604 ms.
  Retrieval stays near 60 ms and the Gateway under 30% of one CPU.
- Each embedding replica encodes one request at a time on 2 threads (a lock and
  `EMBEDDING_THREADS=2`), which matches the observed ceiling of about 163% CPU.
- Two replicas raise throughput at 100 users by 40% and more than halve p95.
- Four replicas add nothing on this machine and make the tail worse (p99 6.6 s):
  embedding used about 5 CPUs, four copies of the model took about 1.5 GiB and
  swap filled up.

**Recommendation for this machine:** 2 replicas of Query Embedding; 1 of the
others. Retrieval, Gateway and Generation were not the constraint in simulated
mode. With a real LLM, the provider's rate limit would be the constraint long
before any of these.

### Limits of the measurements

- 45 s runs, one run per combination: expect noticeable variation, and treat
  small differences as noise.
- The load generator shared the machine with the system under test.
- All four services were scaled together, so the effect of each one alone was not
  isolated.

## 4. Earlier manual experiment

Before this work: 20 requests in mock mode, average 1,531 ms, p95 5,792 ms, no
failures. It used the mock pipeline and is not comparable with the tables above.

The repository also contains an earlier runner for a Kind cluster
(`scripts/run_benchmarks.py`). Kubernetes is not the deployment target and was
not used here.
