# InsureRAG Technical Report

## Insurance Policy Question Answering Using Retrieval-Augmented Generation

## 1. Introduction

InsureRAG is a Retrieval-Augmented Generation application designed to answer questions about insurance policy documents.

Insurance policies often contain lengthy descriptions, coverage conditions, exclusions and numerical tables. Finding specific information manually can be time-consuming, especially when users need to compare details across multiple documents.

InsureRAG addresses this problem by combining document processing, semantic retrieval and language model-based answer generation.

The system retrieves relevant policy information and uses it to generate answers supported by source citations.

This report describes the system architecture, implementation, experiments, monitoring setup, results, limitations and possible improvements.

## 2. Project Objectives

The main objectives of the project are:

- Develop a document-based insurance question-answering application.
- Process insurance policy PDFs.
- Extract textual and structured table information.
- Generate embeddings for semantic retrieval.
- Store document vectors in Qdrant.
- Retrieve relevant information for user questions.
- Generate context-grounded answers.
- Provide document and page-level citations.
- Prevent duplicate document indexing.
- Evaluate application functionality.
- Monitor service performance and application logs.

## 3. System Architecture

The application follows a modular architecture divided into three layers.

### 3.1 Application Layer

The application layer consists of:

- API Gateway.
- Generation service.

The Gateway accepts user requests and coordinates the question-answering workflow.

The Generation service uses retrieved context to generate answers through the configured LLM provider.

### 3.2 Data Layer

The data layer consists of:

- Ingestion service.
- Document Embedding service.
- Query Embedding service.
- Retrieval service.
- Qdrant vector database.

The Ingestion service processes policy documents and stores their embeddings in Qdrant.

The Query Embedding service converts user questions into vectors, while the Retrieval service searches the vector database for relevant information.

### 3.3 Monitoring Layer

The monitoring layer consists of:

- Prometheus.
- Grafana.
- Grafana Alloy.
- Loki.

Prometheus collects metrics, Grafana displays dashboards, Alloy collects container logs and Loki stores the collected logs.

## 4. Technology Stack

| Component | Technology |
|---|---|
| Programming Language | Python |
| API Framework | FastAPI |
| Containerization | Docker |
| Service Orchestration | Docker Compose |
| Vector Database | Qdrant |
| Embedding Model | BAAI/bge-small-en-v1.5 |
| LLM Integration | Groq-compatible API |
| Metrics Collection | Prometheus |
| Dashboards | Grafana |
| Log Collection | Grafana Alloy |
| Log Storage | Loki |
| Testing | Pytest and custom Python scripts |

## 5. Dataset Description

The application uses five insurance policy PDFs:

1. Domestic Travel Insurance.
2. Home Insurance.
3. Motor Insurance.
4. Personal Accident Insurance.
5. International Travel Insurance.

The dataset contains 62 pages.

The data-pipeline acceptance test verified the following indexed chunk counts:

| Document | Chunks |
|---|---:|
| Domestic Travel Insurance | 53 |
| Home Insurance | 39 |
| Motor Insurance | 24 |
| Personal Accident Insurance | 10 |
| International Travel Insurance | 153 |
| **Total** | **279** |

The acceptance test also verified 121 structured table chunks.

The Qdrant collection used by the application is:

`insurance_policies_v1`

The evaluation dataset contains 50 questions covering general policy information, exclusions, structured tables, comparisons and unanswerable questions.

## 6. Implementation

### 6.1 Document Ingestion

The Ingestion service accepts policy PDFs and processes their contents.

The processing workflow includes:

- Document validation.
- Text extraction.
- Structured table extraction.
- Chunk creation.
- Embedding generation.
- Vector storage.
- Duplicate document detection.

### 6.2 Embedding Generation

The configured embedding model is:

`BAAI/bge-small-en-v1.5`

The model generates vector representations of document chunks and user questions.

These vectors support semantic similarity search.

### 6.3 Vector Storage and Retrieval

Qdrant stores the document vectors and associated metadata.

When a user submits a question, the Retrieval service searches the collection and returns relevant information.

The retrieved context is passed to the Generation service.

### 6.4 Answer Generation

The Generation service uses the retrieved policy information to construct an answer.

The application is designed to ground answers in retrieved evidence and support abstention when sufficient evidence is unavailable.

Available source citations help users identify the relevant policy document and page.

## 7. Deployment

The application is deployed using Docker Compose.

The deployment configuration is divided into:

- Application services.
- Data services.
- Monitoring services.

The main Compose file includes the three configuration groups.

The required deployment command is:

```bash
docker compose up --build -d
```

The deployment includes 11 containers:

1. Gateway.
2. Generation.
3. Document Embedding.
4. Query Embedding.
5. Ingestion.
6. Retrieval.
7. Qdrant.
8. Prometheus.
9. Grafana.
10. Loki.
11. Alloy.

The application and monitoring services were successfully started and verified.

During the initial deployment, Docker Hub connectivity timeouts affected image downloads. The application/data services and monitoring services were subsequently started separately.

The existing Qdrant data volume was preserved.

## 8. Testing and Evaluation

Several testing approaches were used to evaluate the application.

### 8.1 Automated Unit and Integration Tests

The test suite was executed using:

```bash
PYTHONPATH=. uv run --group rag python -m pytest tests/ -q
```

**Result: 66 tests passed.**

This verifies the tested application components and integration behavior covered by the existing test suite.

### 8.2 Evaluation Dataset Validation

The evaluation dataset was validated using:

```bash
uv run python evaluation/validate_dataset.py
```

**Result: PASS**

The validation covered:

- 50 evaluation questions.
- Question distribution.
- Unique identifiers.
- Reference ranges.
- Answerability information.

This validates dataset structure and metadata, not independent human approval of every reference answer.

### 8.3 Data-Pipeline Acceptance Testing

The acceptance test was executed using:

```bash
QUERY_EMBEDDING_URL=http://localhost:8005 \
uv run --group rag python scripts/test_data_pipeline_acceptance.py
```

The results were:

| Test | Result |
|---|---|
| Dataset integrity | PASS |
| Document coverage | PASS |
| Structured table coverage | PASS |
| Service readiness | PASS |
| Duplicate document prevention | PASS |
| Invalid PDF handling | PASS |
| Advanced retrieval API | PASS |
| Prometheus metrics | PASS |

**Overall Result: 8/8 tests passed.**

### 8.4 End-to-End Testing

The end-to-end test was executed using:

```bash
uv run --group rag python scripts/test_end_to_end.py
```

The recorded results were:

| Test | Result |
|---|---|
| Frontend | PASS |
| Invalid PDF | PASS |
| Duplicate PDF | PASS |
| General policy question | PASS |
| Exclusion question | PASS |
| Structured table question | PASS |
| Cross-policy comparison | FAIL |
| Unanswerable question | PASS |
| Irrelevant question | PASS |

**Overall Result: 8 passed, 1 failed.**

The cross-policy comparison test did not return the expected answer and citations.

This indicates that retrieval and context selection require further improvement for questions that combine information from multiple policy documents.

## 9. Live Application Verification

The Gateway readiness endpoint was tested:

`http://localhost:8000/health/ready`

The application returned:

```json
{
  "status": "ready",
  "pipeline_mode": "real"
}
```

The interactive API documentation was also accessible:

`http://localhost:8000/docs`

A real question was submitted:

"What is the maximum coverage provided under the international travel insurance policy?"

The application returned:

- A generated answer.
- Citations from the international travel policy.
- Eight retrieved results.
- No abstention.
- Real pipeline mode.
- Approximately 6.76 seconds query latency.

This demonstrates successful execution of the real question-answering workflow for the tested query.

It does not establish that all generated answers are factually correct.

## 10. Performance Experiments

A manual experiment using 20 requests was previously conducted in mock mode.

The recorded results were:

| Metric | Result |
|---|---:|
| Total Requests | 20 |
| Average Latency | 1,531 ms |
| P95 Latency | 5,792 ms |
| Failed Requests | 0 |
| Error Rate | 0% |

These measurements belong to the mock pipeline and must not be interpreted as real LLM pipeline performance.

The real pipeline was separately verified through an individual question-answering request.

A comprehensive real-pipeline load test remains necessary.

## 11. Monitoring and Logging

The monitoring stack includes Prometheus, Grafana, Grafana Alloy and Loki.

### 11.1 Prometheus

Prometheus collects metrics from the configured application targets.

The query:

```promql
up
```

returned eight monitored target series with a value of `1`.

This confirmed that the configured targets were reachable during verification.

### 11.2 Grafana

Seven dashboards were available under the `InsureRAG` folder:

- RAG Overview.
- Infrastructure.
- Service Performance.
- Ingestion.
- Qdrant.
- LLM Operations.
- Load Testing.

The RAG Overview dashboard displayed request counts, request rate, P95 latency, error rate, abstentions and retrieved chunks.

The Ingestion dashboard displayed ingestion attempts, outcomes, indexed chunks, processing duration and extraction-related metrics.

### 11.3 Centralized Logging

Grafana Alloy collected container logs and forwarded them to Loki.

Log queries were tested through Grafana Explore.

Examples included:

```logql
{container=~".+"}
```

```logql
{service="gateway"}
```

```logql
{service="generation"}
```

The monitoring workflow was verified by observing logs from the application services.

## 12. Observed Bottlenecks

The experiments identified several areas that may affect system performance and answer quality.

### 12.1 Retrieval and Context Selection

The cross-policy comparison test failed even though relevant policy information existed in the vector database.

This indicates that retrieving suitable evidence and selecting sufficient context for generation remain important challenges.

### 12.2 LLM Response Time

The real query took approximately 6.76 seconds.

External LLM response time and network conditions can affect the total response latency.

### 12.3 Structured Table Information

Questions involving numerical values and comparisons depend on accurate table extraction and retrieval.

Improving the representation of structured information could improve answer quality.

### 12.4 Limited Evaluation Coverage

The current evaluation dataset contains 50 questions.

A larger and more diverse dataset would provide a stronger basis for evaluating system reliability.

## 13. Limitations

The current implementation has the following limitations:

- The source dataset contains only five insurance policy documents.
- The evaluation dataset contains a limited number of questions.
- Cross-policy comparison requires further improvement.
- Table-based retrieval can be challenging.
- Real-pipeline load testing is not yet comprehensive.
- Mock-mode performance measurements cannot represent real LLM latency.
- Monitoring interfaces are configured for local access.
- Long-term stability and resource utilization require further experiments.

## 14. Future Improvements

The following improvements are recommended:

1. Improve retrieval for multi-document questions.
2. Enhance structured table extraction and representation.
3. Expand the insurance policy dataset.
4. Increase the evaluation question set.
5. Conduct human review of reference answers.
6. Perform larger real-pipeline load tests.
7. Optimize context selection and prompt construction.
8. Improve response latency.
9. Configure monitoring alerts and notifications.
10. Evaluate application behavior under longer workloads.

## 15. Conclusion

InsureRAG demonstrates an integrated approach to insurance policy question answering using Retrieval-Augmented Generation.

The application combines document ingestion, embedding generation, vector storage, semantic retrieval and LLM-based answer generation.

The project successfully passed 66 automated tests and all eight data-pipeline acceptance tests. The evaluation dataset was structurally validated, and the monitoring stack was deployed and verified.

The end-to-end evaluation passed eight of nine scenarios, identifying cross-policy comparison as an area requiring further improvement.

A real question-answering request was also successfully executed.

Overall, the project establishes a functional RAG application with automated testing, performance monitoring and centralized logging. Further improvements in retrieval quality, evaluation coverage and real-pipeline performance testing would strengthen the system.