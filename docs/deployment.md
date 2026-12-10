# InsureRAG Deployment Guide

## 1. Introduction

This document explains how to configure, deploy and run InsureRAG using Docker Compose.

The deployment includes three groups of services:

1. Application services
2. Data services
3. Monitoring services

The main Compose file combines all three groups.

## 2. Prerequisites

Ensure the following tools are installed:

- Docker Engine
- Docker Compose plugin
- Python
- uv
- Git

An API key from the configured LLM provider is required for real LLM answer generation.

## 3. Environment Configuration

The application uses environment variables for service configuration.

Create a local `.env` file using `.env.example` as a reference.

Configure the required values, including:

- LLM provider API key.
- LLM model name.
- Pipeline mode.
- Service URLs.
- Embedding configuration.

For real question answering, ensure that the relevant LLM and pipeline settings are configured for real operation.

**Security note:** Do not share or commit the `.env` file because it may contain API credentials.

## 4. Docker Compose Configuration

The project contains these Compose configuration files:

| File | Purpose |
|---|---|
| `docker-compose.yml` | Main configuration that includes the other Compose files |
| `docker-compose.application.yml` | Gateway and Generation services |
| `docker-compose.data.yml` | Qdrant, embeddings, Ingestion and Retrieval services |
| `docker-compose.monitoring.yml` | Prometheus, Grafana, Loki and Alloy |
| `docker-compose.scale.yml` | Optional: load balancer and replicas (see [load testing](load-testing.md)) |

The data configuration uses the existing Qdrant Docker volume:

`qdrant_dev_data`

The name can be changed with `QDRANT_VOLUME` in `.env`, for an index held in
another volume. A missing volume is created empty on first start.

This volume preserves the existing indexed vector data.

Do not remove this volume during routine deployment or troubleshooting.

## 5. Validate Configuration

Before deployment, validate the Compose configuration:

```bash
docker compose config --quiet
```

If the command completes without errors, the Compose configuration is valid.

## 6. Start the Application

Use the required deployment command:

```bash
docker compose up --build -d
```

This command builds the required images and starts the services in detached mode.

Check the service status:

```bash
docker compose ps
```

The application should include the following services:

- Gateway
- Generation
- Document Embedding
- Query Embedding
- Ingestion
- Retrieval
- Qdrant
- Prometheus
- Grafana
- Loki
- Alloy

### First run: load the documents

The policy PDFs are not stored in Git. Put the five files named in
`datasets/manifest.json` into `datasets/raw/`, start the stack, then run once:

```bash
uv run --group rag python scripts/index_dataset.py
```

The script checks each file's hash. Running it again changes nothing: the
documents are reported as duplicates.

### Failure behaviour

All services use `restart: unless-stopped` and health checks. The
[reliability report](experiments/reliability/report.md) shows what clients see
when Qdrant, the LLM or a replica fails.

## 7. Network-Related Deployment Troubleshooting

During deployment, Docker image downloads may fail because of network connectivity or Docker Hub timeouts.

If the complete deployment command fails while downloading monitoring images, inspect the service status first:

```bash
docker compose ps
```

The application and data services can be started separately:

```bash
docker compose -f docker-compose.application.yml -f docker-compose.data.yml up --build -d
```

Monitoring services can then be started separately:

```bash
docker compose up -d prometheus loki alloy grafana
```

Check the final deployment status:

```bash
docker compose ps
```

This alternative approach is useful when image downloads fail for some services but the remaining application services can be started successfully.

## 8. Verify Application Readiness

Check the Gateway readiness endpoint:

```bash
curl http://localhost:8000/health/ready
```

A successful response should indicate that the application is ready.

Check the interactive API documentation:

`http://localhost:8000/docs`

The API documentation provides access to the available endpoints and request schemas.

## 9. Access Monitoring Services

After successful deployment, the monitoring interfaces are available locally.

| Service | URL |
|---|---|
| Grafana | http://localhost:3000 |
| Prometheus | http://localhost:9090 |
| Loki | http://localhost:3100 |
| Alloy | http://localhost:12345 |

Grafana is the primary interface for viewing dashboards and exploring centralized logs.

## 10. Verify Prometheus Targets

Open the Prometheus interface:

`http://localhost:9090`

Navigate to the Targets page.

The configured application monitoring targets should report an UP status when they are reachable.

You can also execute the following PromQL query:

```promql
up
```

A value of `1` indicates that the corresponding target is being scraped successfully.

## 11. Verify Centralized Logging

Open Grafana and navigate to Explore.

Select Loki as the data source.

Example LogQL query:

```logql
{container=~".+"}
```

To inspect logs from an individual service, use:

```logql
{service="gateway"}
```

```logql
{service="generation"}
```

```logql
{service="qdrant"}
```

Logs become available as services produce new log entries.

## 12. Useful Docker Commands

Check running services:

```bash
docker compose ps
```

View application logs:

```bash
docker compose logs --tail=100
```

View logs for a specific service:

```bash
docker compose logs --tail=100 gateway
```

Follow service logs:

```bash
docker compose logs -f gateway
```

Restart a service:

```bash
docker compose restart gateway
```

Stop the services:

```bash
docker compose stop
```

**Important:** Do not use `docker compose down -v` or remove the Qdrant data volume during normal troubleshooting. Doing so can delete persistent indexed data.

## 13. API Endpoints

The main application endpoints include:

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health/live` | Liveness check |
| GET | `/health/ready` | Readiness check |
| GET | `/metrics` | Prometheus metrics |
| GET | `/` | Root endpoint |
| POST | `/api/v1/query` | Submit a question |
| POST | `/api/v1/documents` | Upload and index a policy PDF |

For request and response details, refer to [API Contracts](api-contracts.md).

## 14. Deployment Verification Checklist

After deployment, verify the following:

- Docker Compose configuration is valid.
- All required containers are running.
- Gateway readiness endpoint responds successfully.
- API documentation is accessible.
- Qdrant is running and the expected collection is available.
- Prometheus targets are reporting UP.
- Grafana dashboards are accessible.
- Loki is receiving application logs.
- A real RAG query returns an answer and available citations.

## 15. Conclusion

InsureRAG is deployed using Docker Compose with separate configuration files for application, data and monitoring services.

The deployment process provides a reproducible way to start and verify the application while preserving the existing Qdrant data volume.