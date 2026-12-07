# Monitoring

Metrics, dashboards, centralised logs and alerts for the Docker Compose
deployment. The Kind (Kubernetes) cluster is **not** monitored by this stack.

## 1. Architecture

```text
Application and data services, Qdrant
                    ──/metrics──────────▶ Prometheus ──▶ alert rules
Alloy (host CPU/memory) ──/metrics──────▶ Prometheus
                                               │
Gateway, Generation ──stdout (JSON)──▶ Alloy ──▶ Loki
                                               │      │
                                               ▼      ▼
                                              Grafana (dashboards, Explore)
```

| Service | Image | Compose file | Memory limit | Data |
|---|---|---|---|---|
| prometheus | `prom/prometheus` | `docker-compose.yml` | none | anonymous volume |
| grafana | `grafana/grafana:13.3.2` | `docker-compose.yml` | 512 MiB | `grafana-data` |
| loki | `grafana/loki:3.7.11` | `docker-compose.yml` | 384 MiB | `loki-data` |
| alloy | `grafana/alloy:v1.22.0` | `docker-compose.yml` | 256 MiB | `alloy-data` |
| gateway, generation | built locally | `docker-compose.application.yml` | none | none |

Both files belong to the same Compose project, so all containers share one
network (`insurerag_default`). Idle, Grafana used about 330 MiB and Loki,
Alloy and Prometheus about 50 MiB each.

## 2. Ports and URLs

All host ports are bound to `127.0.0.1`.

| Service | URL | Use |
|---|---|---|
| Prometheus | <http://localhost:9090> | queries, targets, alerts |
| Grafana | <http://localhost:3000> | dashboards, Explore |
| Loki | <http://localhost:3100> | API only (`/ready`) |
| Alloy | <http://localhost:12345> | pipeline status page |
| Gateway | <http://localhost:8000> | application, `/metrics` |
| Generation | <http://localhost:8004> | `/metrics` |

## 3. Start, stop, verify

Start the application, then monitoring:

```bash
docker compose -f docker-compose.application.yml up -d
docker compose up -d prometheus grafana loki alloy
```

Or everything at once:

```bash
docker compose -f docker-compose.yml -f docker-compose.application.yml up -d
```

Stop monitoring only (containers and data are kept):

```bash
docker compose stop grafana loki alloy prometheus
```

Compose warns about "orphan containers" when only one file is given. Do **not**
add `--remove-orphans`: it would delete the other file's containers.

Verify:

```bash
curl -fsS http://localhost:9090/-/healthy
curl -fsS http://localhost:9090/api/v1/targets   # running services: "up"
curl -fsS http://localhost:9090/api/v1/rules
curl -fsS http://localhost:8000/metrics | grep rag_
curl -fsS http://localhost:8004/metrics | grep rag_
curl -I http://localhost:3000                    # 302 to the login page
curl -fsS http://localhost:3100/ready            # "ready" after about 15 s
```

Check the configuration files before restarting a service:

```bash
P="$PWD/infrastructure/monitoring/prometheus"
docker run --rm --entrypoint promtool -v "$P:/etc/prometheus:ro" prom/prometheus \
  check config /etc/prometheus/prometheus.yml
docker run --rm --entrypoint promtool -v "$P:/rules:ro" -w /rules prom/prometheus \
  test rules alerts.test.yml
docker run --rm -v "$PWD/infrastructure/monitoring/loki/loki.yml:/etc/loki/loki.yml:ro" \
  grafana/loki:3.7.11 -config.file=/etc/loki/loki.yml -verify-config
docker run --rm -e COMPOSE_PROJECT=insurerag \
  -v "$PWD/infrastructure/monitoring/alloy/config.alloy:/etc/alloy/config.alloy:ro" \
  grafana/alloy:v1.22.0 validate /etc/alloy/config.alloy
```

After editing a config file, restart that service
(`docker compose restart prometheus`).

## 4. Prometheus

`infrastructure/monitoring/prometheus/prometheus.yml` scrapes every 15 s:

| Job | Target |
|---|---|
| `gateway` | `gateway:8000/metrics` |
| `generation` | `generation:8000/metrics` |
| `host` | Alloy's built-in Unix exporter (CPU and memory only) |
| `query-embedding`, `document-embedding`, `ingestion`, `retrieval` | `:8000/metrics` |
| `qdrant` | `qdrant:6333/metrics` |

The last two rows are down unless `docker-compose.data.yml` is running. The
`ServiceUnavailable` alert does not cover them.

It loads `alerts.yml` from the same folder.

## 5. Grafana

Log in at <http://localhost:3000> as `admin` / `admin`; Grafana asks for a new
password. To choose the initial password instead, set `GRAFANA_ADMIN_PASSWORD`
in `.env` **before** the first start (it has no effect once `grafana-data`
exists).

Provisioned from `infrastructure/monitoring/grafana/`:

- datasources **Prometheus** (`http://prometheus:9090`) and **Loki**
  (`http://loki:3100`);
- dashboards in the **InsureRAG** folder.

| Dashboard | Shows |
|---|---|
| RAG Overview | requests, request rate, P95 latency, error rate, abstentions, retrieved chunks |
| Service Performance | Gateway and Generation latency and request rate |
| LLM Operations | input, output and total tokens by model, request rate, latency, abstentions |
| Infrastructure | service availability, scraped instances, host CPU and memory, service CPU and memory |
| Qdrant | **no panels yet**: metrics are scraped, use Explore |
| Ingestion | **no panels yet**: metrics are scraped, use Explore |
| Load Testing | request rate, average and P95 latency, error rate (Compose Gateway only) |

Dashboards are read-only in the UI. Edit the JSON files to change them.

## 6. Logs: Alloy and Loki

Alloy (`alloy/config.alloy`) discovers this project's containers through the
Docker socket and ships their output to Loki with the labels `service` and
`container`.

- `prometheus`, `grafana`, `loki` and `alloy` are excluded.
- Access lines for `/metrics` and health checks are dropped.
- Strings shaped like Groq API keys are masked.
- Container environment variables are not collected.

Loki (`loki/loki.yml`) stores logs on the local filesystem and deletes them
after 7 days.

In Grafana, open **Explore**, choose **Loki**, and run for example:

```logql
{service=~"gateway|generation"}
{service="gateway"} | json | event="query_completed"
{service="gateway"} | json | event=~"upstream_.*|query_failed"
```

## 7. Request ID correlation

The Gateway creates a `request_id` for each query, returns it in the response
(body and `X-Request-ID` header) and sends it to Generation in `X-Request-ID`.
Both write it in their JSON logs:

```json
{"service": "gateway", "request_id": "…", "duration_ms": 1556.6, "retrieved_count": 1, "retrieved_chunk_ids": ["…"], "abstained": false, "simulated": true, "event": "query_completed", "timestamp": "…"}
```

Find both sides of one request:

```logql
{service=~"gateway|generation"} | json | request_id="PASTE-ID-HERE"
```

Questions, answers and keys are not logged. `request_id` is deliberately not a
Loki label, because every value is unique.

## 8. Alerts

| Alert | Condition | For | Severity |
|---|---|---|---|
| `HighQueryLatency` | P95 query latency > 10 s | 5 min | warning |
| `HighErrorRate` | Gateway error share > 5 % (safe with no traffic) | 5 min | critical |
| `ServiceUnavailable` | `up == 0` for job `gateway` or `generation` | 2 min | critical |

Alerts are **visible only** in Prometheus (<http://localhost:9090/alerts>).
There is no Alertmanager, so nothing is sent by email, Slack or any other
channel. That would need Alertmanager or Grafana contact points.

`alerts.test.yml` checks the firing logic with synthetic series.

## 9. Metrics that are not implemented

| Missing | Why |
|---|---|
| Dashboards and alerts for embedding, retrieval, ingestion and Qdrant | not built; the metrics are scraped |
| LLM cost | needs per-model price configuration |
| Per-container CPU and memory | no container exporter |

## 10. Known limitations

- **Kubernetes is not scraped or logged.** The 1 / 2 / 4 replica comparison
  cannot be made in Grafana; see `load-testing.md` for the measured results.
- The Compose Gateway cannot be scaled, because of its fixed host port.
- The Generation latency histogram stops at 10 s, so its percentiles cannot
  show anything slower.
- `increase()` and `rate()` do not count the first sample of a new series. Just
  after a restart, token and request-rate panels read low.
- Counter panels labelled "since start" reset when a service restarts.
- While `PIPELINE_MODE=mock`, retrieval is simulated, so chunk counts and
  latency say nothing about real vector search.
- Alloy mounts the Docker socket, which is root-equivalent access.
- Prometheus keeps its data in an anonymous volume. It survives restarts and
  `up`, but `docker compose down` leaves it behind and a new container starts
  empty.
