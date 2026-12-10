# InsureRAG API contracts

All ports are bound to `127.0.0.1`. Clients use the Gateway; the other services
are internal. Each service publishes its schema at `/docs` and `/openapi.json`,
and every service has `GET /health/live`, `GET /health/ready` and `GET /metrics`.
There is no authentication, so do not expose these ports.

| Service | Port | Main endpoint |
|---|---:|---|
| Gateway | 8000 | `POST /api/v1/query`, `POST /api/v1/documents` |
| Ingestion | 8001 | `POST /ingest` |
| Document Embedding | 8002 | `POST /embed` |
| Retrieval | 8003 | `POST /retrieve` |
| Generation | 8004 | `POST /generate` |
| Query Embedding | 8005 | `POST /embed` |
| Qdrant | 6333 | Qdrant REST API |

## Request IDs

The Gateway creates one ID per request, returns it in the `X-Request-ID` header
and in the body, and forwards it to every downstream service. Each service logs
it as `request_id`, so one query can be followed in Loki.

## Gateway: `POST /api/v1/query`

| Field | Type | Default | Rule |
|---|---|---|---|
| `question` | string | required | 1–2000 characters after trimming spaces |
| `include_contexts` | boolean | `false` | also return the retrieved chunks and token usage |

```bash
curl -s http://localhost:8000/api/v1/query -H 'Content-Type: application/json' \
  -d '{"question": "What is the maximum insured age for domestic travel?"}'
```

Response (`200`):

| Field | Meaning |
|---|---|
| `request_id`, `question` | echo |
| `answer` | answer text, or the standard abstention sentence |
| `abstained` | `true` when the documents do not support an answer |
| `citations[]` | `chunk_id`, `document_id`, `document_name`, `page`, `section`, `source_url`; empty when abstained |
| `retrieved_count` | chunks given to the model |
| `latency_ms` | time inside the Gateway |
| `simulated` | `true` for the mock LLM or mock pipeline |
| `pipeline_mode` | `real` or `mock` |
| `contexts[]` | only with `include_contexts`: `chunk_id`, `document_id`, `document_name`, `page`, `text` |
| `usage` | only with `include_contexts`: `input_tokens`, `output_tokens` |

The Gateway abstains if the model abstains, cites nothing, or cites a chunk it
was not given.

## Gateway: `POST /api/v1/documents`

`multipart/form-data` with `file` (a `.pdf`) and optional `allow_review`
(`true` accepts pages that need manual review, such as OCR text). Response:
`request_id`, `document_id`, `filename`, `status` (`indexed` or `duplicate`),
`pages`, `chunks_indexed`, `latency_ms`, `pages_requiring_review`.

```bash
curl -s http://localhost:8000/api/v1/documents -F 'file=@policy.pdf' -F allow_review=true
```

## Errors

Errors are JSON `{"detail": ...}` and carry no stack trace.

| Status | When |
|---:|---|
| 400 | upload is not a readable PDF |
| 413 | upload larger than the limit |
| 422 | invalid request body; a page cannot be extracted; review required |
| 429 | another upload is being ingested |
| 502 | a downstream service returned an error |
| 503 | a downstream service or the LLM is unavailable or rate limited |
| 504 | a downstream service or the LLM timed out |

Only failed connections are retried (twice) between the Gateway and the services,
so a request is never processed twice.

## Internal contracts

**Query and Document Embedding, `POST /embed`:** `{"texts": [1–64 strings],
"input_type": "query" | "document"}` → `{"embeddings": [[384 numbers]], "model",
"dimensions": 384, "latency_ms"}`. Texts over 512 tokens are rejected with 422.

**Retrieval, `POST /retrieve`:** `vector` (384 numbers, required), `question`
(turns on routing, reranking and neighbour expansion), `top_k` (1–20, default
5), `candidate_k` (default 20), `expand_neighbors`, `max_contexts` → `chunks`
with `chunk_id`, `document_id`, `document_name`, `page`, `section`, `text`,
`score`, `source_url`.

**Generation, `POST /generate`:** `{"question", "contexts": [up to 20 chunks]}`
→ `answer`, `cited_chunk_ids`, `abstained`, `input_tokens`, `output_tokens`,
`latency_ms`, `simulated`.
