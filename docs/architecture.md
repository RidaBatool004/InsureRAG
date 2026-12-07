# Architecture

InsureRAG answers questions about insurance policy PDFs with page citations.
Request and response fields are in [api-contracts.md](api-contracts.md);
startup and testing are in [deployment.md](deployment.md).

## Services

| Service | Responsibility | Host port | Compose file |
|---|---|---:|---|
| gateway | Web page, query and upload API, citation checks | 8000 | `docker-compose.application.yml` |
| generation | Grounded answer from the supplied contexts (Groq) | 8004 | `docker-compose.application.yml` |
| ingestion | PDF validation, OCR, tables, chunking, indexing | 8001 | `docker-compose.data.yml` |
| document-embedding | Embeds chunks | 8002 | `docker-compose.data.yml` |
| query-embedding | Embeds questions | 8005 | `docker-compose.data.yml` |
| retrieval | Dense and advanced retrieval | 8003 | `docker-compose.data.yml` |
| qdrant | Vector storage | 6333 | `docker-compose.data.yml` |

Both embedding services run the same image and model
(`BAAI/bge-small-en-v1.5`, 384 dimensions, CPU). All host ports are bound to
`127.0.0.1`. Monitoring is a third Compose file, see
[monitoring.md](monitoring.md).

## Query workflow (`PIPELINE_MODE=real`)

```text
browser ─▶ gateway ─▶ query-embedding            vector
                   ─▶ retrieval ─▶ qdrant        contexts
                   ─▶ generation ─▶ Groq         answer + cited chunk IDs
        ◀─ answer + document name, page, section
```

The gateway abstains when generation abstains, cites nothing, or cites a chunk
ID that was not retrieved. With no contexts, generation abstains without
calling the LLM.

`PIPELINE_MODE=mock` (the default) skips embedding and retrieval and uses
synthetic chunks. Uploads are refused in this mode.

## Ingestion workflow

```text
browser ─▶ gateway ─▶ ingestion ─▶ document-embedding ─▶ qdrant
```

1. Reject files that are not PDFs, over 50 MB or over 100 pages.
2. Extract native text; OCR pages without a text layer (Tesseract, with a
   background-removal fallback).
3. Add reviewed table rows from `datasets/structured/tables.json`, bound to the
   PDF's SHA-256.
4. Refuse pages needing review unless `allow_review=true`.
5. Chunk by tokens (256, overlap 26) and give each chunk an ID derived from the
   file hash, index version and position.
6. If every ID already exists, report `duplicate`; otherwise embed and upsert.

A PDF listed in `datasets/manifest.json` (matched by hash) keeps its manifest
filename and `document_id`, whatever it is called when uploaded.

## Retrieval workflow

With only a vector, retrieval is dense search. With the question as well (what
the gateway sends), it also routes to the policies named in the question,
reranks with lexical, numeric and phrase scores, keeps at least one result per
named policy and adds neighbouring text chunks from the same page. See
[retrieval-v1.md](retrieval-v1.md).

## Storage

Qdrant collection `insurance_policies_v1`, cosine distance. The payload keeps
`document_id`, `document_name`, `page`, `section`, `text`, `content_type`,
`chunk_index`, `document_hash`, `index_version` and review flags. Data lives in
the `qdrant_data` volume.
