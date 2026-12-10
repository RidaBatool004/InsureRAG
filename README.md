# InsureRAG

Question answering over five insurance policy documents with Retrieval-Augmented
Generation. Answers cite the document and page they come from, and the system
declines to answer when the documents do not support one.

FastAPI microservices, Qdrant, Prometheus, Grafana, Loki and Alloy, deployed with
Docker Compose.

## Problem

Insurance policy wordings are long, mix prose with benefit tables and scanned
pages, and differ between products. A reader needs a specific figure or
condition, sometimes compared across two policies, with a page to check it on.
A plain language model would guess; this system answers from the documents or
says that it cannot.

## Objectives

- Answer questions about five policies with page-level citations.
- Abstain on unanswerable and unrelated questions.
- Run as independent, observable services that can be scaled.
- Measure answer quality, retrieval choices, load behaviour and failure handling.

## Features

- PDF ingestion with table handling, OCR and duplicate detection
- Policy-aware retrieval with reranking and neighbouring-chunk expansion
- Grounded generation with citation validation and abstention
- Load balancing and replicas for the stateless services
- Metrics, seven dashboards, three alerts, centralized logs, request IDs
- Automated RAG evaluation, parameter experiments, load and reliability tests

## Technology

| Area | Choice |
|---|---|
| Services | Python 3.12, FastAPI |
| Vector database | Qdrant 1.15.5 |
| Embeddings | `BAAI/bge-small-en-v1.5` |
| LLM | Groq, `openai/gpt-oss-20b` (judge: `openai/gpt-oss-120b`) |
| Load balancer, load test | HAProxy 3.2, Locust |
| Monitoring | Prometheus, Grafana, Loki, Alloy |
| Deployment | Docker Compose |

## Architecture

PDF → parsing → cleaning → chunking → document embedding → Qdrant, and
user → gateway → query embedding → retrieval → generation → answer with
citations. Diagrams: [docs/architecture.md](docs/architecture.md).

## Documentation

| Document | Content |
|---|---|
| [Technical report](docs/technical-report.md) | design, experiments, results, limitations |
| [Architecture](docs/architecture.md) | diagrams and service responsibilities |
| [Deployment](docs/deployment.md) | setup, indexing, troubleshooting |
| [API contracts](docs/api-contracts.md) | endpoints, fields, errors |
| [Dataset](docs/dataset.md) | policy documents and evaluation questions |
| [Monitoring](docs/monitoring.md) | metrics, dashboards, alerts, logs, cost |
| [Load testing](docs/load-testing.md) | method, replicas, results |
| [Implementation audit](docs/implementation-audit.md) | requirement-by-requirement status |

Experiment evidence: [RAG evaluation](docs/experiments/rag_evaluation/) ·
[retrieval parameters](docs/experiments/retrieval_experiments/) ·
[load testing](docs/experiments/load_testing/) ·
[reliability](docs/experiments/reliability/) ·
[Qdrant](docs/experiments/qdrant/)

## Requirements

- Docker Engine with the Compose plugin (2.24 or newer for the scaling override)
- About 6 GB of RAM and 10 GB of free disk
- A Groq API key
- [uv](https://docs.astral.sh/uv/) and Python 3.12 for tests and experiments
- The five policy PDFs in `datasets/raw/` (not in Git; names, hashes and sources
  are in `datasets/manifest.json`)

## Quick start

```bash
cp .env.example .env          # then set GROQ_API_KEY
docker compose up --build -d
docker compose ps             # wait until services are healthy
```

The first start downloads the embedding model. On a machine without an index,
load the documents once:

```bash
uv run --group rag python scripts/index_dataset.py
```

Ask a question at <http://localhost:8000> or:

```bash
curl -s http://localhost:8000/api/v1/query -H 'Content-Type: application/json' \
  -d '{"question": "What is the maximum insured age for domestic travel?"}'
```

| Interface | URL |
|---|---|
| Web page and API | http://localhost:8000 (`/docs` for the schema) |
| Grafana | http://localhost:3000 |
| Prometheus | http://localhost:9090 |
| Loki | http://localhost:3100 |
| Alloy | http://localhost:12345 |

Never run `docker compose down -v`: it deletes the vector index and other
volumes. `docker compose down` is safe.

## API

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/v1/query` | ask a question |
| POST | `/api/v1/documents` | upload and index a PDF |
| GET | `/health/live`, `/health/ready`, `/metrics` | health and metrics |

Fields and errors: [docs/api-contracts.md](docs/api-contracts.md).

## Dataset

Five policy wordings (62 pages): domestic air travel, home, motor, personal
accident and international travel. 50 evaluation questions: 15 factual, 10
conditional, 10 cross-document, 5 exclusion, 5 unanswerable, 5 irrelevant.
Details: [docs/dataset.md](docs/dataset.md).

## Starting the parts separately

```bash
docker compose -f docker-compose.application.yml -f docker-compose.data.yml up --build -d
docker compose up -d prometheus loki alloy grafana
```

Replicas behind a load balancer: see [docs/load-testing.md](docs/load-testing.md).

## Monitoring

Grafana at <http://localhost:3000>, folder `InsureRAG`. Alerts at
<http://localhost:9090/alerts>. Logs in Grafana → Explore → Loki; search for the
`request_id` of a response. Details: [docs/monitoring.md](docs/monitoring.md).

## Troubleshooting

| Symptom | Check |
|---|---|
| `503` on a query | `docker compose logs --tail=50 generation`; usually the LLM rate limit or key |
| Every answer abstains | the collection is empty: run `scripts/index_dataset.py` |
| Answers marked `simulated` | set `PIPELINE_MODE=real` and `LLM_MODE=real` in `.env` |
| A port is already in use | stop the other program; ports are 3000, 3100, 6333, 8000–8005, 9090, 12345 |
| Index looks empty after moving machines | set `QDRANT_VOLUME` in `.env` to the volume that holds it |

## Tests

```bash
uv run --group rag python -m pytest -q                       # unit tests
uv run python evaluation/validate_dataset.py                 # evaluation set
QUERY_EMBEDDING_URL=http://localhost:8005 \
  uv run --group rag python scripts/test_data_pipeline_acceptance.py
uv run python -m scripts.test_end_to_end                     # needs LLM quota
```

## Experiments

```bash
# RAG quality (resumable)
uv run python evaluation/run_rag_evaluation.py collect
uv run python evaluation/run_rag_evaluation.py judge
uv run python evaluation/run_rag_evaluation.py report

# Chunk size, overlap and top-k, on in-memory copies of the index
uv run --group rag python evaluation/run_parameter_experiments.py retrieval
uv run --group rag python evaluation/run_parameter_experiments.py llm
uv run --group rag python evaluation/run_parameter_experiments.py report

# Load tests across replicas
uv run --group benchmark python scripts/run_scaling_benchmarks.py infrastructure
uv run --group benchmark python scripts/run_scaling_benchmarks.py real
uv run --group benchmark python scripts/run_scaling_benchmarks.py report

# Failure scenarios and Qdrant verification
uv run python scripts/run_reliability_tests.py
uv run python scripts/verify_qdrant.py
```

## Layout

| Path | Content |
|---|---|
| `services/` | gateway, generation, embedding, ingestion, retrieval |
| `infrastructure/` | load balancer and monitoring configuration |
| `docker-compose*.yml` | application, data, monitoring and scaling |
| `datasets/` | manifest, reviewed tables, evaluation questions |
| `evaluation/` | RAG evaluation and parameter experiments |
| `scripts/` | indexing, acceptance, load and reliability tests |
| `load-testing/` | Locust scenario |
| `tests/` | unit tests |

## Known limitations

- Answers depend on text extraction; scanned pages use OCR that no person has
  fully proofread.
- Human approval of the evaluation review is done (Rida and Khadija); one
  reference answer (A013) still needs checking against its source.
- Groq's free tier (8,000 tokens a minute, 200,000 a day for each model) limits
  how much real-LLM testing fits in a day.
- Everything runs on one machine; Qdrant is a single node.
- No authentication or TLS; all ports bind to localhost.
- Alerts are visible in Prometheus only; no notification channel is configured.
- Loki stops storing logs when the disk is more than 95% full, with no alert.

See the [technical report](docs/technical-report.md) for what was and was not
tested.
