# InsureRAG Monitoring and Centralized Logging

## 1. Introduction

InsureRAG includes a monitoring and logging layer to provide operational visibility into the deployed application.

The monitoring setup uses Prometheus, Grafana, Grafana Alloy and Loki.

These tools help observe application performance, service availability, ingestion activity and container logs.

The monitoring services are deployed through Docker Compose.

## 2. Monitoring Architecture

The monitoring architecture consists of two main workflows.

### Metrics Monitoring

Application Services → Prometheus → Grafana

Prometheus collects metrics exposed by the application services. Grafana uses Prometheus as a data source to visualize these metrics through dashboards.

### Centralized Logging

Application Container Logs → Grafana Alloy → Loki → Grafana

Grafana Alloy discovers the application containers and collects their logs. The collected logs are forwarded to Loki, where they can be queried through Grafana.

## 3. Monitoring Components

### 3.1 Prometheus

Prometheus is responsible for collecting application and infrastructure metrics.

It scrapes configured monitoring targets and stores their time-series data.

The monitored services include:

- Gateway
- Generation
- Document Embedding
- Query Embedding
- Ingestion
- Retrieval
- Qdrant
- Alloy host metrics exporter
- Load balancer (only while `docker-compose.scale.yml` is running)

Gateway, Generation, Query Embedding and Retrieval are discovered through DNS,
so every replica is scraped as its own target.

Prometheus is available locally at:

`http://localhost:9090`

### 3.2 Grafana

Grafana provides dashboards for visualizing metrics and exploring logs.

It uses two configured data sources:

| Data Source | URL |
|---|---|
| Prometheus | `http://prometheus:9090` |
| Loki | `http://loki:3100` |

Grafana is available locally at:

`http://localhost:3000`

### 3.3 Grafana Alloy

Grafana Alloy collects logs from application containers.

Its responsibilities include:

- Discovering Docker containers.
- Identifying application services.
- Attaching service and container labels.
- Collecting container logs.
- Filtering selected health and metrics request logs.
- Redacting matching Groq API key patterns.
- Forwarding logs to Loki.

Alloy is available locally at:

`http://localhost:12345`

### 3.4 Loki

Loki is used for centralized log storage.

It receives logs from Grafana Alloy and makes them available for querying through Grafana.

Loki is available locally at:

`http://localhost:3100`

## 4. Grafana Dashboards

Seven dashboards, in the `InsureRAG` folder, provisioned from
`infrastructure/monitoring/grafana/dashboards/`.

| Dashboard | Panels |
|---|---|
| RAG Overview | requests, success and failure counts, request rate, average / P95 / P99 latency, error rate, abstentions, retrieved chunks |
| Service Performance | Gateway percentiles; embedding latency, throughput and failures; retrieval latency, stage latency, chunk count and failures |
| LLM Operations | input / output / total tokens, generation rate, latency, errors, abstentions, estimated cost |
| Ingestion | outcomes, documents indexed, duplicates, failures, chunks, duration, OCR pages, extraction failures |
| Qdrant | availability, collections, vectors, memory, REST rate, duration, search latency, failures |
| Infrastructure | availability of every service, host CPU and memory, per-service CPU and memory |
| Load Testing | latency, rate and errors, healthy instances, requests per replica, load balancer sessions |

Panels show data only after the matching activity. Counters are held in each
process and restart at zero with it.

### Metric names

| Area | Metrics |
|---|---|
| Gateway | `rag_gateway_requests_total{status,mode}`, `rag_query_duration_seconds`, `rag_gateway_abstentions_total`, `rag_retrieved_chunks` |
| Embedding | `rag_embedded_texts_total{input_type}`, `rag_embedding_duration_seconds`, `rag_embedding_errors_total` |
| Retrieval | `rag_retrieval_requests_total{status}`, `rag_retrieval_duration_seconds`, `rag_retrieval_stage_duration_seconds{stage}`, `rag_retrieval_context_count`, `rag_retrieval_errors_total` |
| Generation | `rag_generation_requests_total{status,mode}`, `rag_generation_duration_seconds`, `rag_llm_tokens_total{direction,model}`, `rag_generation_abstentions_total` |
| Ingestion | `rag_ingestion_documents_total{status}`, `rag_ingestion_chunks_total`, `rag_ingestion_duration_seconds`, `rag_ocr_pages_total`, `rag_extraction_failures_total` |
| Qdrant | `collections_total`, `collections_vector_total`, `rest_responses_*`, `memory_*_bytes` |

## 5. LLM cost

Estimated in Grafana as provider-reported tokens × list price: USD 0.17 per
million input tokens and USD 0.36 per million output tokens for
`openai/gpt-oss-20b`
([Groq model page](https://console.groq.com/docs/model/openai/gpt-oss-20b),
read 2026-12-10). Both prices are dashboard variables. The estimate ignores the
cached-input discount, covers only the application (not the evaluation judge)
and is not a bill.

## 6. Alerts

Rules are in `infrastructure/monitoring/prometheus/alerts.yml`.

| Alert | Condition | For | Severity |
|---|---|---|---|
| `HighQueryLatency` | P95 query latency above 10 s | 5 min | warning |
| `HighErrorRate` | more than 5% of Gateway queries fail | 5 min | critical |
| `ServiceUnavailable` | an application service or Qdrant cannot be scraped, or has no instance | 2 min | critical |

Unit tests (synthetic series, no load needed):

```bash
docker run --rm --entrypoint promtool \
  -v "$PWD/infrastructure/monitoring/prometheus:/rules:ro" -w /rules \
  prom/prometheus:v3.16.0 test rules alerts.test.yml
```

Firing alerts are visible at `http://localhost:9090/alerts`. **No notification
channel is configured**: nothing is sent by email, chat or pager. The live
firing of `ServiceUnavailable` is part of the
[reliability tests](experiments/reliability/report.md).

## 7. Centralized logs

Alloy reads the logs of this Compose project's application containers (not the
monitoring containers), drops health and scrape lines, masks anything shaped
like a Groq key, and sends the rest to Loki. Application logs are JSON.

| Field | Where |
|---|---|
| `timestamp`, `event`, `service` | every application event |
| `request_id` | every query and upload event |
| `duration_ms` | completed operations |
| `retrieved_chunk_ids`, `cited_chunk_ids`, `abstained`, `simulated` | query events |
| `status`, `document_id` | ingestion events |

In Grafana → Explore → Loki:

```logql
{service=~".+"} |= "<request_id from the response>"
{service="gateway"} | json | event="upstream_unavailable"
```

Verified on 2026-12-10: one request ID returned the matching events from
Gateway, Query Embedding, Retrieval and Generation.

## 8. Limitations

- After the scaled deployment is removed, the `loadbalancer` target stays listed
  as down until Prometheus is restarted.
- Interfaces are local only and have no TLS.
- No notification channel.
- CPU and memory are per Python process; there is no per-container exporter.
- No long-term retention or trend analysis has been done.
