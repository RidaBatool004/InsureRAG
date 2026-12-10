# InsureRAG system architecture

A microservice RAG system that answers questions about five insurance policy
documents with page-level citations. Docker Compose is the deployment target.

## 1. Overview

![InsureRAG system architecture: application, data and monitoring services](images/architecture.svg)

The same system as two data flows:

```mermaid
flowchart LR
    subgraph offline["Offline: ingestion"]
        PDF[Policy PDFs] --> ING[Ingestion :8001<br/>parse, OCR, clean, chunk]
        TAB[(Reviewed table<br/>registry)] --> ING
        ING --> DEMB[Document Embedding :8002]
        DEMB --> ING
        ING --> Q[(Qdrant :6333<br/>insurance_policies_v1)]
    end

    subgraph online["Online: question answering"]
        U([User]) --> GW[API Gateway :8000]
        GW --> QEMB[Query Embedding :8005]
        GW --> RET[Retrieval :8003<br/>route, search, rerank,<br/>expand context]
        RET --> Q
        GW --> GEN[Generation :8004<br/>grounded prompt]
        GEN --> LLM[[Groq API<br/>gpt-oss-20b]]
        GW --> A([Answer with citations])
    end
```

## 2. A query, step by step

```mermaid
sequenceDiagram
    participant U as User
    participant G as Gateway
    participant E as Query Embedding
    participant R as Retrieval
    participant Q as Qdrant
    participant L as Generation
    U->>G: POST /api/v1/query
    G->>E: question (X-Request-ID)
    E-->>G: 384-number vector
    G->>R: vector and question
    R->>R: which policies are named?
    R->>Q: nearest 20 chunks per named policy
    R->>R: rerank, balance across policies, add neighbours
    R-->>G: chunks with document and page
    G->>L: question and chunks
    L->>L: LLM answers from the chunks only
    L-->>G: answer, cited chunk IDs, abstained, tokens
    G->>G: abstain if no valid citation
    G-->>U: answer, citations, request_id
```

## 3. Services

| Service | State | Replicable | Responsibility |
|---|---|---|---|
| Gateway | none | yes | validation, orchestration, citations, abstention, upload endpoint |
| Query Embedding | model cache | yes | embeds questions |
| Retrieval | none | yes | policy routing, vector search, lexical reranking, neighbour expansion |
| Generation | none | yes | grounded prompt, LLM call, token accounting |
| Ingestion | upload lock | no (one upload at a time) | PDF extraction, chunking, indexing, duplicate detection |
| Document Embedding | model cache | not needed (offline path) | embeds chunks |
| Qdrant | **stateful** | not by Compose replicas | vectors and chunk metadata |

Embedding model: `BAAI/bge-small-en-v1.5` (384 dimensions, 512-token input).
Chunks: 256 tokens with 26 overlap, plus one chunk per reviewed table row.

## 4. Scaling

`docker-compose.scale.yml` puts HAProxy in front of the four stateless services.

```mermaid
flowchart LR
    U([Client]) --> LB[HAProxy :8080<br/>round robin, health checks]
    LB --> G1[Gateway ×N]
    G1 --> LB
    LB --> E[Query Embedding ×N]
    LB --> R[Retrieval ×N]
    LB --> L[Generation ×N]
    R --> Q[(Qdrant ×1)]
```

HAProxy finds replicas through Docker DNS, sends traffic only to healthy ones
and retries only failed connections. See [load-testing.md](load-testing.md).

## 5. Observability

```mermaid
flowchart LR
    S[Application services] -- /metrics --> P[Prometheus :9090]
    QD[(Qdrant)] -- /metrics --> P
    H[Alloy host exporter] --> P
    P --> GF[Grafana :3000<br/>7 dashboards]
    P --> AL[Alert rules]
    S -- container logs --> AY[Grafana Alloy]
    AY --> LK[Loki :3100]
    LK --> GF
```

Details: [monitoring.md](monitoring.md).

## 6. Reliability

| Concern | Handling |
|---|---|
| Startup order | health checks; dependants wait for healthy services |
| Slow dependency | Gateway upstream timeout; LLM timeout 30 s |
| Transient failure | failed connections retried twice; LLM client retries with back-off |
| Failure reporting | short JSON errors (502 / 503 / 504), no stack traces |
| Bad input | request validation; PDF type, size and content checks |
| Repeated upload | deterministic chunk IDs from the file hash: reported as `duplicate` |
| Shutdown | Uvicorn finishes in-flight requests on SIGTERM |

Test evidence: [reliability report](experiments/reliability/report.md).

## 7. Compose layout

`docker-compose.yml` includes `docker-compose.application.yml`,
`docker-compose.data.yml` and `docker-compose.monitoring.yml`.
`docker-compose.scale.yml` is an optional override and must be combined with the
three files directly. All published ports bind to `127.0.0.1`. Persistent data
is in named volumes; `docker compose down -v` deletes them and must not be used.

## 8. Limits of this design

- Qdrant is a single node: if it stops, queries fail until it returns.
- All replicas run on one machine, so scaling adds no hardware.
- Ingestion handles one upload at a time and is not a distributed transaction.
- The LLM is external; its rate limit bounds real throughput.
- No authentication or TLS: localhost use only.
