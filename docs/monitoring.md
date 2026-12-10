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

The project includes seven dashboards.

| Dashboard | Purpose |
|---|---|
| RAG Overview | General application and query performance |
| Infrastructure | Host and container resource monitoring |
| Service Performance | Application service performance |
| Ingestion | Document ingestion activity and outcomes |
| Qdrant | Vector database monitoring |
| LLM Operations | LLM-related application metrics |
| Load Testing | Request and performance observations during testing |

All dashboards are organized under the `InsureRAG` folder in Grafana.

## 5. RAG Overview Dashboard

The RAG Overview dashboard provides a summary of question-answering activity.

Its panels include:

- Total requests.
- Request rate.
- P95 query latency.
- Query error rate.
- Abstentions.
- Average retrieved chunks.
- Requests per second by status.

During the initial live verification, the dashboard displayed:

| Metric | Observed Value |
|---|---:|
| Total requests | 2 |
| Request rate | 0.004 requests/second |
| P95 query latency | 9.75 seconds |
| Query error rate | 0% |
| Abstentions | 0 |
| Average retrieved chunks | 8 |

These values represent an early monitoring snapshot with a small number of requests. They should not be interpreted as a representative performance benchmark.

## 6. Ingestion Dashboard

The Ingestion dashboard tracks document processing activity.

Its panels include:

- Document ingestion outcomes.
- Total ingestion attempts.
- Newly indexed chunks.
- Average ingestion duration.
- OCR pages processed.
- Extraction failures.
- Ingestion duration distribution.

During verification, the dashboard displayed two ingestion attempts:

- One duplicate document attempt.
- One invalid document attempt.

No new chunks were indexed during these attempts.

This is expected because the submitted valid document was identified as a duplicate, while the invalid PDF was rejected.

The zero newly indexed chunks value does not represent the total number of chunks already stored in Qdrant.

## 7. Prometheus Verification

The Prometheus targets were verified using the following query:

```promql
up
```

The monitoring setup returned eight target series with a value of `1`.

These included:

- Alloy host exporter.
- Document Embedding.
- Gateway.
- Generation.
- Ingestion.
- Qdrant.
- Query Embedding.
- Retrieval.

A value of `1` indicates that Prometheus successfully scraped the corresponding target.

## 8. Centralized Log Verification

Loki was verified through Grafana Explore.

The following LogQL query was used to inspect available container logs:

```logql
{container=~".+"}
```

Service-specific queries included:

```logql
{service="gateway"}
```

```logql
{service="generation"}
```

```logql
{service="qdrant"}
```

After application activity was generated, logs became available for the application services.

This verified the log collection and forwarding workflow.

## 9. Useful Monitoring Queries

### All Available Container Logs

```logql
{container=~".+"}
```

### Gateway Logs

```logql
{service="gateway"}
```

### Generation Service Logs

```logql
{service="generation"}
```

### Ingestion Service Logs

```logql
{service="ingestion"}
```

### Retrieval Service Logs

```logql
{service="retrieval"}
```

### Prometheus Target Availability

```promql
up
```

The availability of individual metrics depends on the configured instrumentation and whether the corresponding operations have occurred.

## 10. Monitoring Verification Results

The following monitoring components were verified:

| Component | Verification |
|---|---|
| Prometheus | Running and collecting configured targets |
| Grafana | Accessible and displaying dashboards |
| Loki | Receiving application logs |
| Grafana Alloy | Running and collecting container logs |
| Prometheus data source | Configured and working |
| Loki data source | Configured and working |
| RAG Overview dashboard | Displaying metrics |
| Ingestion dashboard | Displaying ingestion metrics |
| Other project dashboards | Available in Grafana |

## 11. Limitations

The current monitoring implementation has the following limitations:

- Monitoring interfaces are configured for local access.
- No external alert notification system is configured.
- Dashboard values depend on the amount of application activity.
- Some metrics remain zero until the corresponding operation occurs.
- Initial observations are not sufficient to establish long-term performance trends.
- The log collection configuration includes filtering of selected health and metrics requests.

## 12. Future Improvements

Potential improvements include:

- Configuring alert rules for service failures.
- Adding notification channels.
- Monitoring longer-term resource usage.
- Adding more detailed retrieval and generation metrics.
- Improving dashboard annotations.
- Establishing performance thresholds.
- Conducting longer monitoring experiments.

## 13. Conclusion

The monitoring layer provides visibility into InsureRAG through metrics collection, dashboards and centralized logging.

Prometheus collects service metrics, Grafana visualizes performance, Alloy collects container logs and Loki stores them for investigation.

The monitoring components were successfully deployed and verified during application testing.