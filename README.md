# InsureRAG
## Insurance Policy Question Answering Using Retrieval-Augmented Generation

InsureRAG is a document question-answering application that uses Retrieval-Augmented Generation (RAG) to answer questions about insurance policy documents. It retrieves relevant policy information and generates answers supported by document and page citations.

The project provides a pipeline for document ingestion, text and table extraction, embedding generation, vector storage, semantic retrieval and answer generation. It also includes automated testing, performance metrics, dashboards and centralized logging.

## 1. Project Objectives

- Build a question-answering system for insurance policy documents.
- Process and index insurance policy PDFs.
- Extract relevant text and structured table information.
- Generate document embeddings for semantic search.
- Retrieve relevant policy content using Qdrant.
- Generate answers grounded in retrieved information.
- Provide document and page-level citations.
- Prevent duplicate document indexing.
- Evaluate system functionality and data-pipeline reliability.
- Monitor application services and centralize logs.

## 2. Main Features

- PDF document ingestion.
- Text extraction and structured table processing.
- Document and query embedding services.
- Semantic retrieval using Qdrant.
- Context-based answer generation.
- Source document and page citations.
- REST API built with FastAPI.
- Duplicate document prevention.
- Automated unit and integration tests.
- Data-pipeline acceptance testing.
- Prometheus metrics.
- Grafana dashboards.
- Centralized logging through Grafana Alloy and Loki.
- Docker Compose deployment.

## 3. Technology Stack

| Component | Technology |
|---|---|
| Programming language | Python |
| API framework | FastAPI |
| Containerization | Docker |
| Service orchestration | Docker Compose |
| Vector database | Qdrant |
| Embedding model | BAAI/bge-small-en-v1.5 |
| LLM integration | Groq-compatible API |
| Metrics collection | Prometheus |
| Dashboards | Grafana |
| Log storage | Loki |
| Log collection | Grafana Alloy |
| Automated testing | Pytest and custom Python scripts |

## 4. System Architecture

The application is organized into three main layers:

1. **Application Layer:** API Gateway and Generation service.
2. **Data Layer:** Document Embedding, Query Embedding, Ingestion, Retrieval and Qdrant.
3. **Monitoring Layer:** Prometheus, Grafana, Loki and Grafana Alloy.

See [System Architecture](docs/architecture.md).

## 5. Project Structure

Important project directories include:

- `services/` — Application and data-processing services.
- `infrastructure/monitoring/` — Prometheus, Grafana, Loki and Alloy configuration.
- `datasets/raw/` — Source insurance policy PDFs.
- `datasets/evaluation/` — Evaluation questions and reference data.
- `tests/` — Automated tests.
- `scripts/` — Acceptance and utility scripts.
- `evaluation/` — Evaluation dataset validation.
- `docs/` — Technical documentation.
- `docker-compose.yml` — Main Compose configuration.

## 6. Prerequisites

- Docker Engine
- Docker Compose plugin
- Python
- uv
- Git
- An LLM provider API key for real answer generation

## 7. Environment Configuration

Create a local environment file using `.env.example` as a reference.

Configure the required environment variables, including the LLM provider credentials and application settings.

Do not commit `.env` or expose API keys in source code or documentation.

## 8. Installation and Deployment

Clone the repository and navigate to the project directory.

Install the project dependencies using the instructions in [Deployment Documentation](docs/deployment.md).

Validate the Docker Compose configuration:

```bash
docker compose config --quiet
```

Start the complete application:

```bash
docker compose up --build -d
```

Check the running containers:

```bash
docker compose ps
```

Check Gateway readiness:

```bash
curl http://localhost:8000/health/ready
```

The application API is available at:

`http://localhost:8000`

Interactive API documentation:

`http://localhost:8000/docs`

## 9. API Usage

The main question-answering endpoint is:

`POST /api/v1/query`

Example request:

```json
{
  "question": "What is covered under the international travel insurance policy?"
}
```

Example cURL request:

```bash
curl -X POST http://localhost:8000/api/v1/query \
  -H "Content-Type: application/json" \
  -d '{"question":"What is covered under the international travel insurance policy?"}'
```

The response contains the generated answer, available source citations and query metadata.

See [API Documentation](docs/api-contracts.md) for additional details.

## 10. Dataset

The system uses five insurance policy PDFs:

- Domestic Travel Insurance
- Home Insurance
- Motor Insurance
- Personal Accident Insurance
- International Travel Insurance

The data-pipeline acceptance test verified five documents, 62 pages and 121 structured table chunks.

See [Dataset Documentation](docs/dataset.md).

## 11. Testing

Run the automated test suite:

```bash
PYTHONPATH=. uv run --group rag python -m pytest tests/ -q
```

Run the data-pipeline acceptance test:

```bash
QUERY_EMBEDDING_URL=http://localhost:8005 \
uv run --group rag python scripts/test_data_pipeline_acceptance.py
```

Validate the evaluation dataset:

```bash
uv run python evaluation/validate_dataset.py
```

The recorded test results and evaluation details are available in the technical documentation.

## 12. Monitoring and Logging

The project uses:

- Prometheus for metrics collection.
- Grafana for dashboards.
- Grafana Alloy for log collection.
- Loki for centralized log storage.

Monitoring interfaces:

| Service | URL |
|---|---|
| Grafana | http://localhost:3000 |
| Prometheus | http://localhost:9090 |
| Loki | http://localhost:3100 |
| Alloy | http://localhost:12345 |

See [Monitoring Documentation](docs/monitoring.md).

## 13. Performance Testing

The project includes load-testing scripts and a Grafana dashboard for observing request rate, latency and error rate.

See [Load Testing Documentation](docs/load-testing.md) for recorded experiments and their limitations.

## 14. Technical Documentation

Additional project documentation:

- [System Architecture](docs/architecture.md)
- [Deployment Guide](docs/deployment.md)
- [API Contracts](docs/api-contracts.md)
- [Dataset Documentation](docs/dataset.md)
- [Monitoring and Logging](docs/monitoring.md)
- [Load Testing](docs/load-testing.md)
- [Technical Report](docs/technical-report.md)

## 15. Limitations

- Answer quality depends on document extraction and retrieval quality.
- Cross-policy comparison requires further improvement.
- LLM response time depends on the configured provider and network conditions.
- The available evaluation dataset covers a limited number of questions.
- Recorded mock-mode performance results should not be interpreted as real-pipeline benchmarks.
- Monitoring interfaces are currently configured for local access.

## 16. Future Improvements

- Improve retrieval across multiple policy documents.
- Enhance structured table extraction and retrieval.
- Expand the evaluation dataset.
- Improve answer accuracy and citation quality.
- Conduct additional real-pipeline load tests.
- Improve monitoring and alert notifications.
- Optimize application response time.

## 17. Conclusion

InsureRAG provides an integrated solution for querying insurance policy documents using Retrieval-Augmented Generation. It combines document processing, semantic retrieval, LLM-based answer generation, source citations, automated testing and operational monitoring in a Docker Compose-based application.