# InsureRAG System Architecture

## 1. Overview

InsureRAG follows a modular microservice-based architecture in which document processing, embedding generation, retrieval, answer generation and monitoring are handled by separate services.

The system uses Retrieval-Augmented Generation (RAG) to answer questions about insurance policy documents. Instead of relying entirely on the language model's internal knowledge, the application retrieves relevant information from the indexed policy documents and uses that information to generate answers with source citations.

The architecture consists of three main layers:

1. Application Layer
2. Data Layer
3. Monitoring Layer

## 2. High-Level Architecture

The system follows this workflow:

**User → API Gateway → Query Embedding → Retrieval → Qdrant → Generation → API Response**

Document ingestion follows a separate workflow:

**PDF Documents → Ingestion Service → Document Embedding → Qdrant**

Monitoring operates alongside the application services:

**Application Services → Prometheus → Grafana**

**Application Container Logs → Grafana Alloy → Loki → Grafana**

## 3. Application Layer

The application layer handles user requests and answer generation.

### 3.1 API Gateway

The Gateway acts as the main entry point for the application.

Responsibilities:

- Accept user questions through REST API endpoints.
- Validate incoming requests.
- Coordinate query processing.
- Communicate with the retrieval and generation services.
- Return generated answers and source citations.
- Expose health and Prometheus metrics endpoints.

The Gateway is exposed on port `8000`.

### 3.2 Generation Service

The Generation service receives retrieved context and generates answers using the configured LLM provider.

Responsibilities:

- Receive the user's question and retrieved context.
- Construct the prompt for answer generation.
- Generate context-grounded answers.
- Support answer abstention when sufficient evidence is unavailable.
- Return generated responses to the Gateway.

The service uses a Groq-compatible API configuration for real LLM generation.

## 4. Data Layer

The data layer manages document processing, embeddings, storage and retrieval.

### 4.1 Ingestion Service

The Ingestion service processes insurance policy PDFs.

Responsibilities:

- Accept PDF documents.
- Extract document content.
- Process structured tables.
- Divide extracted content into chunks.
- Generate document embeddings through the embedding service.
- Store processed information in Qdrant.
- Prevent duplicate document indexing.
- Track ingestion outcomes and processing duration.

### 4.2 Document Embedding Service

This service generates vector embeddings for document chunks.

The configured embedding model is:

`BAAI/bge-small-en-v1.5`

The generated vectors are stored in Qdrant with associated document metadata.

### 4.3 Query Embedding Service

The Query Embedding service converts user questions into vector representations using the configured embedding model.

These vectors are used to retrieve semantically relevant policy information.

### 4.4 Retrieval Service

The Retrieval service searches the vector database for relevant document chunks.

Responsibilities:

- Receive embedded user queries.
- Search for semantically relevant content.
- Retrieve policy information and metadata.
- Return relevant context to the application.
- Support retrieval of text and structured table information.

### 4.5 Qdrant Vector Database

Qdrant stores document embeddings and their associated metadata.

The indexed collection used by the application is:

`insurance_policies_v1`

The stored information supports semantic retrieval and source identification.

## 5. Monitoring Layer

The monitoring layer provides operational visibility into the application.

### 5.1 Prometheus

Prometheus collects application and infrastructure metrics from configured targets.

These metrics help monitor:

- Service availability.
- Request rates.
- Query latency.
- Error rates.
- Retrieval activity.
- Ingestion activity.
- Embedding operations.

### 5.2 Grafana

Grafana provides dashboards for visualizing the collected metrics.

The project includes dashboards for:

- RAG Overview
- Infrastructure
- Service Performance
- Ingestion
- Qdrant
- LLM Operations
- Load Testing

### 5.3 Grafana Alloy

Grafana Alloy discovers application containers and collects their logs.

It forwards the collected logs to Loki.

### 5.4 Loki

Loki stores and indexes the collected logs.

Users can explore application logs through Grafana using LogQL queries.

## 6. End-to-End Workflows

### 6.1 Document Ingestion Workflow

1. A policy PDF is submitted to the Ingestion service.
2. The service checks whether the document has already been processed.
3. Document text and structured tables are extracted.
4. The extracted content is divided into chunks.
5. The Document Embedding service generates embeddings.
6. The generated vectors and metadata are stored in Qdrant.
7. The ingestion result and relevant metrics are recorded.

### 6.2 Question Answering Workflow

1. A user submits a question through the API Gateway.
2. The Gateway forwards the question for processing.
3. The Query Embedding service converts the question into a vector.
4. The Retrieval service searches Qdrant.
5. Relevant document chunks are returned.
6. The Generation service uses the retrieved context to generate an answer.
7. The Gateway returns the answer and available citations to the user.

### 6.3 Monitoring Workflow

1. Application services expose metrics.
2. Prometheus collects the metrics.
3. Grafana visualizes the metrics through dashboards.
4. Grafana Alloy collects container logs.
5. Alloy forwards the logs to Loki.
6. Grafana allows users to explore both metrics and logs.

## 7. Deployment Architecture

The project uses Docker Compose to run the application, data and monitoring services.

The Compose configuration is divided into:

- `docker-compose.application.yml`
- `docker-compose.data.yml`
- `docker-compose.monitoring.yml`

The main `docker-compose.yml` includes these configuration files.

This separation makes the deployment configuration easier to maintain and understand.

## 8. Architecture Benefits

- Modular service responsibilities.
- Independent application components.
- Separation of document ingestion and question answering.
- Reusable embedding and retrieval services.
- Persistent vector storage.
- Centralized metrics and logging.
- Easier troubleshooting and maintenance.
- Support for automated testing and evaluation.

## 9. Architectural Limitations

- The quality of answers depends on extraction and retrieval quality.
- Complex comparisons across multiple documents may require improved context selection.
- External LLM response time depends on provider availability and network conditions.
- The current monitoring deployment is configured for local access.
- Further testing is required to establish production-scale performance.