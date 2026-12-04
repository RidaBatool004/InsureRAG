# InsureRAG API Contracts

## Common Requirements

All services expose:

- GET /health/live
- GET /health/ready
- GET /metrics

Services communicate using JSON REST APIs.

The gateway generates an X-Request-ID header and
propagates it to downstream services.

## Embedding Service

POST /embed

Request:
- texts: list of strings
- input_type: document or query

Response:
- embeddings: list of 384-dimensional vectors
- model: string
- dimensions: integer
- latency_ms: float

## Ingestion Service

POST /ingest

Request:
- multipart PDF file

Response:
- document_id: string
- filename: string
- status: indexed or duplicate
- pages: integer
- chunks_indexed: integer
- latency_ms: float

## Retrieval Service

POST /retrieve

Request:
- vector: list of 384 floats
- top_k: integer

Response:
- chunks: list of retrieved chunk objects
- latency_ms: float

Each retrieved chunk contains:
- chunk_id
- document_id
- document_name
- page
- section
- text
- score
- source_url

## Generation Service

POST /generate

Request:
- question: string
- contexts: list of retrieved chunk objects

Response:
- answer: string
- cited_chunk_ids: list of strings
- abstained: boolean
- input_tokens: integer
- output_tokens: integer
- latency_ms: float

## API Gateway

POST /api/v1/query

Request:
- question: string

Response:
- request_id
- question
- answer
- abstained
- citations
- latency_ms
- retrieved_count

POST /api/v1/documents

Request:
- multipart PDF file

This endpoint must be protected before public deployment.