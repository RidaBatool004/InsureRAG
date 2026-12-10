# InsureRAG API Documentation

## 1. Introduction

InsureRAG exposes REST API endpoints through its FastAPI-based Gateway.

The API allows users to submit questions about insurance policy documents and receive answers generated using retrieved document context.

The API also provides health-check and metrics endpoints.

## 2. Base URL

When running locally, the Gateway is available at:

`http://localhost:8000`

Interactive API documentation:

`http://localhost:8000/docs`

OpenAPI documentation:

`http://localhost:8000/openapi.json`

## 3. Health Endpoints

### 3.1 Liveness Check

**Endpoint:**

`GET /health/live`

**Purpose:**

Checks whether the Gateway application is running.

**Example request:**

```bash
curl http://localhost:8000/health/live
```

### 3.2 Readiness Check

**Endpoint:**

`GET /health/ready`

**Purpose:**

Checks whether the application is ready to receive requests.

**Example request:**

```bash
curl http://localhost:8000/health/ready
```

A successful response from the running application:

```json
{
  "status": "ready",
  "pipeline_mode": "real"
}
```

## 4. Question Answering API

### 4.1 Submit a Question

**Method:** POST

**Endpoint:**

`/api/v1/query`

**Purpose:**

Accepts a question about insurance policies, retrieves relevant document context and generates an answer.

### Request Headers

```http
Content-Type: application/json
```

### Request Body

The request uses the `QueryRequest` schema.

The required field is:

| Field | Type | Required | Description |
|---|---|---|---|
| question | String | Yes | User's question about insurance policy documents |

### Example Request

```json
{
  "question": "What is the maximum coverage provided under the international travel insurance policy?"
}
```

### Example cURL Request

```bash
curl -X POST http://localhost:8000/api/v1/query \
  -H "Content-Type: application/json" \
  -d '{
    "question": "What is the maximum coverage provided under the international travel insurance policy?"
  }'
```

### Response Information

A successful query response can contain:

- Generated answer.
- Source citations.
- Retrieved document information.
- Query latency.
- Number of retrieved results.
- Abstention status.
- Pipeline mode.
- Simulation status.

The exact response schema should be checked through the running OpenAPI documentation.

### Example Response Structure

The following is an illustrative structure, not a fixed response fixture:

```json
{
  "answer": "The answer generated from the retrieved policy information.",
  "citations": [],
  "latency_ms": 0,
  "retrieved_count": 0,
  "abstained": false,
  "simulated": false,
  "pipeline_mode": "real"
}
```

The actual response values depend on the question, available policy evidence and LLM response.

## 5. Document API

### 5.1 Document Operation

**Method:** POST

**Endpoint:**

`/api/v1/documents`

**Purpose:**

Provides the document-related API operation exposed by the Gateway.

The exact request format, supported fields and response schema should be obtained from the live OpenAPI specification:

`http://localhost:8000/docs`

The Ingestion service is responsible for processing and indexing policy documents.

## 6. Prometheus Metrics Endpoint

**Method:** GET

**Endpoint:**

`/metrics`

**Purpose:**

Exposes application metrics in Prometheus format.

Example request:

```bash
curl http://localhost:8000/metrics
```

The available metrics depend on the operations performed by the application.

Metrics support monitoring of request activity, latency, errors and other application operations.

## 7. API Error Handling

The API may return errors when:

- A request contains invalid data.
- Required fields are missing.
- A document cannot be processed.
- A downstream service is unavailable.
- An internal processing operation fails.

Clients should check the HTTP status code and response body before assuming a request was successful.

## 8. Citation Handling

The question-answering API can return citations associated with retrieved policy information.

Citations help users identify the source document and page used to support an answer.

Citation availability depends on the retrieved context and the information returned by the application.

## 9. API Testing

The following commands can be used to verify the main API functionality.

Check Gateway readiness:

```bash
curl http://localhost:8000/health/ready
```

Submit a test question:

```bash
curl -X POST http://localhost:8000/api/v1/query \
  -H "Content-Type: application/json" \
  -d '{"question":"What is covered under the international travel insurance policy?"}'
```

Inspect available API routes:

`http://localhost:8000/docs`

## 10. Conclusion

The InsureRAG API provides a REST interface for interacting with the insurance policy question-answering system.

The Gateway coordinates the query workflow and returns generated answers with available source citations. Health and metrics endpoints support application verification and monitoring.