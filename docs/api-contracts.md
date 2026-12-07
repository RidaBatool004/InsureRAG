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

Request (multipart):
- file: PDF
- document_id: string, optional (default: manifest ID if the hash is known,
  else the file hash)
- source_url: string, optional
- allow_review: boolean, optional, default false

Errors: 400 invalid PDF, 413 too large, 422 pages need review
(`detail.review_pages`) or extraction failed, 429 busy, 503 unavailable.

Response:
- document_id: string
- filename: string
- status: indexed or duplicate
- pages: integer
- chunks_indexed: integer
- latency_ms: float
- pages_requiring_review: list of integers

## Retrieval Service

POST /retrieve

Request:
- vector: list of 384 floats
- top_k: integer (1-20)
- question: string, optional; enables advanced retrieval (the gateway sends it)
- candidate_k, expand_neighbors, max_contexts: optional, see retrieval-v1.md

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
- score (null for neighbour chunks)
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
- simulated
- pipeline_mode

POST /api/v1/documents

Request (multipart):
- file: PDF
- allow_review: boolean, optional, default false

Response: the ingestion response plus request_id. Errors 400, 413, 422, 429 and
503 are passed through from ingestion; 504 on timeout; 503 when
PIPELINE_MODE is not real.

This endpoint has no authentication. It must be protected before public
deployment.