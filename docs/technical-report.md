# InsureRAG technical report

Insurance policy question answering with Retrieval-Augmented Generation.
Results are from 2026-12-10 on one laptop (12 CPUs, 6.7 GiB RAM).

Status labels: **Tested** (implemented and tested), **Not tested** (implemented,
not executed), **Not implemented**, **Not feasible here**.

## 1. Introduction

InsureRAG answers questions about five insurance policy wordings and cites the
document and page behind each answer. It runs as FastAPI microservices on Docker
Compose with Qdrant for vector search and Prometheus, Grafana, Loki and Alloy for
observability.

## 2. Problem statement

Policy wordings mix long prose, benefit tables and scanned pages. Users need a
specific figure or condition, sometimes compared across two products, and must be
able to check it. An ungrounded language model can state a wrong figure with
confidence. The system must answer from the documents, show where, and decline
otherwise.

## 3. Objectives

Grounded, cited answers; abstention on unanswerable and unrelated questions;
independently deployable and scalable services; measured quality, retrieval
choices, load behaviour and failure handling.

## 4. Technology selection

| Choice | Reason |
|---|---|
| FastAPI | typed request contracts and OpenAPI for each service |
| Qdrant | single container, persistent volume, REST metrics, supports sharding and replication |
| `BAAI/bge-small-en-v1.5` | small enough to run on CPU; 384 dimensions |
| `openai/gpt-oss-20b` on Groq | hosted, so no local GPU; free tier |
| HAProxy | health-checked round robin over replicas resolved through Docker DNS |
| Locust | scripted users in Python, CSV output |
| Docker Compose | the assignment's deployment target; no Kubernetes added |

## 5. System architecture

```mermaid
flowchart LR
    U([User]) --> GW[Gateway] --> QE[Query Embedding]
    GW --> RT[Retrieval] --> Q[(Qdrant)]
    GW --> GN[Generation] --> LLM[[LLM API]]
    PDF[PDFs] --> IN[Ingestion] --> DE[Document Embedding]
    IN --> Q
```

Full diagrams, including scaling and observability:
[architecture.md](architecture.md).

## 6. Dataset

| Policy | Indexed chunks |
|---|---:|
| Domestic air travel | 53 |
| Home | 39 |
| Motor | 24 |
| Personal accident | 10 |
| International travel | 153 |
| **Total** (62 pages, 121 of the chunks are table rows) | **279** |

Evaluation set: 50 questions (15 factual, 10 conditional, 10 cross-document,
5 exclusion, 5 unanswerable, 5 irrelevant). Reference answers were checked
against the pages by AI review, and Rida and Khadija approved 49 of them; A013
still needs checking against the source. See [dataset.md](dataset.md).

## 7. Offline pipeline (Tested)

PDF validation (type, size, header) → native text extraction, with OCR for
scanned pages → removal of table regions that are replaced by reviewed table
rows → cleaning → token chunking (256 tokens, 26 overlap) → one chunk per table
row → document embedding → upsert into Qdrant. Chunk IDs are derived from the
file hash and parser version, so a repeated upload is reported as a duplicate and
adds nothing.

## 8. Online pipeline (Tested)

The Gateway validates the question, embeds it, and sends vector and text to
Retrieval. Retrieval identifies the policies named in the question, searches 20
candidates in each, reranks with a lexical score, gives each named policy a share
of the results, and adds neighbouring chunks. Generation prompts the model with
those chunks only and asks for the chunk IDs it used. The Gateway abstains if the
model abstains or cites nothing valid.

**Cross-policy comparison fix.** The end-to-end comparison of arm-loss benefits
failed at the start of this work: the ranked results favoured one policy, and
after the first fix the answer was still wrong because the policy names inflated
the lexical score of general clauses. Each named policy now gets its own share of
the results and reranking uses the question without the policy names. Phrases
such as "insured car" or "home burglary endorsement" were then added to the
router. The comparison check passes with all four percentages and citations from
both policies.

## 9. Containerization (Tested)

Each service has its own Dockerfile (`docker build --check` reports no
warnings). `docker-compose.yml` includes application, data and monitoring files:
11 containers, health checks, restart policies, named volumes, ports bound to
localhost. Command: `docker compose up --build -d`.

## 10. Independent scaling (Tested)

`docker-compose.scale.yml` runs 1, 2 or 4 replicas of Gateway, Query Embedding,
Retrieval and Generation behind HAProxy. Replicas received equal shares of the
requests. Prometheus discovers every replica through DNS.

## 11. Qdrant persistence (Tested)

279 points, same sample IDs and settings before and after a container restart.
On a temporary two-node cluster, 2 shards with replication factor 2 were active
on both nodes and reads returned identical results with one node stopped. The
production collection stays single-shard, single-copy. Details:
[Qdrant verification](experiments/qdrant/README.md).

## 12. Monitoring (Tested)

Prometheus scrapes every service, Qdrant and host metrics. Seven Grafana
dashboards cover throughput, latency percentiles, errors, embedding, retrieval,
generation, tokens, cost, ingestion, Qdrant, availability, CPU and memory. Every
panel query was executed against the live Prometheus, and all 85 panels were
rendered with data ([screenshots](experiments/monitoring/dashboards/)).

LLM cost is estimated from provider-reported tokens at USD 0.17 per million
input and USD 0.36 per million output
([Groq](https://console.groq.com/docs/model/openai/gpt-oss-20b), read
2026-12-10). The 44 evaluation queries used 119,901 input and 15,816 output
tokens: about USD 0.026, or USD 0.0006 a query. The free tier charged nothing.

## 13. Centralized logging (Tested)

Alloy ships application container logs to Loki and masks key-shaped strings. One
request ID returned the matching events from Gateway, Query Embedding, Retrieval
and Generation. Loki was later found to have stopped ingesting for two hours
because the disk was over its 90% limit, with no alert; the limit was raised and
ingestion verified again ([details](monitoring.md)).

## 14. Alerting (Tested; no notifications)

`HighQueryLatency`, `HighErrorRate` and `ServiceUnavailable` have `promtool` unit
tests. `ServiceUnavailable` was observed firing when Qdrant was stopped, and
`HighErrorRate` when the LLM quota ran out. No notification channel is
configured.

## 15. Automated RAG evaluation (Tested; all 50 questions)

Real answers through the public API; metrics follow the Ragas definitions and are
judged by `openai/gpt-oss-120b`. Method:
[README](experiments/rag_evaluation/README.md).

| Scope | n | Answer relevancy | Faithfulness | Context precision | Context recall | Answer correctness |
|---|---:|---:|---:|---:|---:|---:|
| All answerable | 40 | 0.799 | 0.995 | 0.864 | 0.950 | 0.821 |
| Simple factual | 15 | 0.904 | 1.000 | 0.934 | 1.000 | 0.938 |
| Complex / conditional | 10 | 0.738 | 1.000 | 0.775 | 1.000 | 0.806 |
| Cross-document | 10 | 0.666 | 1.000 | 0.829 | 0.896 | 0.688 |
| Exclusions | 5 | 0.874 | 0.960 | 0.867 | 0.800 | 0.761 |

Abstention is scored separately: 10 of 10 unanswerable or irrelevant questions
declined, no unsupported answers, 3 false abstentions in 40 answerable (accuracy
0.94). Relevancy and correctness count the false abstentions as zero; the other
three metrics cover the 37 answered questions. Page recall 0.94. Latency p50
1.87 s, p95 10.2 s (the tail includes waiting for the provider's rate limit).

The questions were collected in two sessions on 2026-12-10 (44, then 6 when the
daily token limit allowed) with the same code and settings. The router had been
extended after failures on this set, so these are not unseen-test scores.
Cross-document comparison is the weakest category. Causes of the failures:
[error analysis](experiments/rag_evaluation/error_analysis.md).

## 16. Retrieval experiments (Partial)

One parameter varied at a time from chunk size 256, overlap 10%, top-k 5, each on
a separate in-memory index. Retrieval metrics are page-level, over all 40
answerable questions. 1024-token chunks exceed the embedding model's 512-token
input, so their vector is the weighted mean of two windows.

| Chunk | Overlap | Top-k | Chunks | Hit rate | MRR | Precision | Page recall | Context chars | Retrieval ms |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 256 | 10% | 5 | 279 | 0.950 | 0.822 | 0.433 | 0.938 | 9,374 | 19 |
| 512 | 10% | 5 | 216 | 0.975 | 0.838 | 0.365 | 0.963 | 15,286 | 22 |
| 1024 | 10% | 5 | 188 | 0.975 | 0.833 | 0.344 | 0.963 | 19,174 | 23 |
| 256 | 0% | 5 | 272 | 0.950 | 0.856 | 0.402 | 0.938 | 9,326 | 19 |
| 256 | 20% | 5 | 289 | 0.950 | 0.846 | 0.424 | 0.938 | 9,508 | 20 |
| 256 | 10% | 3 | 279 | 0.925 | 0.817 | 0.489 | 0.887 | 8,083 | 19 |
| 256 | 10% | 10 | 279 | 0.950 | 0.822 | 0.330 | 0.938 | 11,942 | 19 |

![chunk size](experiments/retrieval_experiments/A_chunk_size.svg)
![overlap](experiments/retrieval_experiments/B_chunk_overlap.svg)
![top-k](experiments/retrieval_experiments/C_top_k.svg)

Judge-scored context quality on 5 of the questions (a small sample):

| Configuration | Context precision | Context recall |
|---|---:|---:|
| overlap 0%, top-k 5 | 0.71 | 1.00 |
| overlap 10%, top-k 5 | 0.70 | 0.90 |
| overlap 20%, top-k 5 | 0.72 | 0.90 |
| overlap 10%, top-k 3 | 0.66 | 0.90 |
| overlap 10%, top-k 10 | 0.70 | 0.93 |
| 512 and 1024 tokens | not scored | not scored |

The scores for 512 and 1024 tokens were discarded: the judge prompt had cut off
22% and 51% of their text. The limit is fixed, but the judge's daily quota did
not allow a rerun.

**Analysis.** Larger chunks raise page recall by 2.5 points but send 63% to 105%
more text to the model and lower precision. Part of that gain is mechanical: a
bigger chunk covers more of a page. Overlap changes little. Top-k 3 loses recall;
top-k 10 adds text without adding recall.

**Recommended: chunk size 256, overlap 10%, top-k 5** (the current setting). It
reaches the same recall as top-k 10 with 21% less context, and 512 would send 63%
more context, which matters under an 8,000 token-a-minute limit. Overlap 0%
scored slightly higher MRR; the difference (0.03 on 40 questions) is too small to
justify reindexing.

**Answer quality by chunk size (partial).**

| Chunk tokens | Answer relevancy | Faithfulness | Context precision | Context recall | Answer correctness | Input tokens | End-to-end ms |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 256 | 0.885 | 1.000 | 0.733 | 1.000 | 0.925 | 2,870 | 1,655 |
| 512 | 0.855 | 1.000 | 0.625 | 1.000 | 0.832 | 3,584 | 1,959 |
| 1024 | 0.885 | 1.000 | 0.800 | 1.000 | 0.892 | 4,185 | 1,812 |

The run was stopped by choice after 20 of 24 answers (run of 2026-12-10). The
table covers the 5 questions all three sizes answered (A001, A009, B001, B007,
B011). Two 1024-token requests failed with HTTP 502 (A014, A015) and are in
[failures.jsonl](experiments/retrieval_experiments/failures.jsonl); the upstream error was not recovered from the logs, so the
cause is unconfirmed. Those two are therefore outside the comparison, which may
flatter 1024. Five questions cannot separate these sizes on quality.

**Not tested:** answer metrics for the overlap and top-k settings. CPU use per
configuration was not measured; peak process memory was 396–429 MB.

On the existing retrieval benchmark (E1), the router and ranking changes moved
page recall from 0.838 to 0.913, hit rate from 0.925 to 0.950 and MRR from 0.854
to 0.822
([before](experiments/evaluation/retrieval_comparison.csv),
[after](experiments/evaluation_final_router/retrieval_comparison.csv)).

## 17. Load testing

**Simulated LLM (Tested):** 15 combinations of 1–100 users and 1, 2, 4
replicas, no failed requests.

| Users | req/s 1 / 2 / 4 replicas | p95 ms 1 / 2 / 4 replicas |
|---:|---|---|
| 1 | 0.50 / 0.48 / 0.52 | 190 / 190 / 270 |
| 10 | 4.7 / 4.7 / 4.6 | 200 / 200 / 200 |
| 25 | 11.3 / 11.2 / 11.7 | 300 / 240 / 220 |
| 50 | 21.0 / 22.2 / 22.0 | 840 / 360 / 370 |
| 100 | 23.9 / 33.4 / 33.5 | 3000 / 1400 / 3000 |

![throughput](experiments/load_testing/throughput.svg)
![p95](experiments/load_testing/p95_latency.svg)

**Real LLM (Tested, small):**

| Users | Requests | Failed | req/s | p50 ms | p95 ms | Mean time in generation ms |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 4 | 0 | 0.03 | 2,900 | 3,300 | 2,587 |
| 3 | 10 | 1 | 0.07 | 4,100 | 40,928 | 12,996 |

One replica, 120 s per run, 30-40 s wait between a user's requests, run on
2026-12-10. With three users, time in Generation rose five-fold while embedding
and retrieval stayed under 40 ms, and one request returned 503. This fits the
provider's 8,000 tokens-a-minute limit (an answer needs about 3,100), although
the log for that request was lost to the Loki fault described in
[monitoring](monitoring.md). Concurrency was not raised further.
A 100-user real-LLM test is **not feasible** on this account: 8,000 tokens a
minute allows under 3 answers a minute.

CPU, memory, P50, P99 and per-replica counts:
[load testing](load-testing.md).

## 18. Reliability testing (Tested)

| Scenario | Observed behaviour |
|---|---|
| Blank, oversized or missing question | 422 |
| Corrupt or non-PDF upload | 400; collection unchanged |
| Same PDF twice | `duplicate`, no new vectors |
| LLM rejects the key; Generation stopped | 502; 503, short messages |
| Qdrant stopped | 503 in 61 ms; alert fired; recovered with 279 points |
| 100 simultaneous requests (simulated LLM) | 100 of 100 succeeded, max 5.2 s |
| One of two embedding replicas killed | 99 of 99 requests succeeded |
| SIGTERM | exit code 0 |

An irrelevant question and a topic absent from the corpus were both declined
with no citations. All ten scenarios passed, 31 of 31 checks. Details and
limits: [reliability](experiments/reliability/README.md).

## 19. Results and analysis

- Factual questions are answered well (correctness 0.94) and stay grounded
  (faithfulness 0.99 overall).
- Comparisons are the weak point (correctness 0.69): they need the right chunk from two
  documents, and fail through routing, chunk ranking or an over-cautious model.
- The system errs toward abstaining: no unsupported answers, three missed ones.
- Page-level retrieval metrics overstate success when the right page but the
  wrong chunk is retrieved.

## 20. Bottlenecks

1. **LLM rate limit** — bounds real throughput far below anything else.
2. **Query embedding** — with one replica, time in the service rose from 177 ms
   to 1,604 ms between 50 and 100 users. Each replica encodes one request at a
   time on 2 threads. Two replicas gave 40% more throughput.
3. **Machine memory** — four replicas filled swap; p99 reached 6.6 s with no
   extra throughput.

Recommended here: 2 Query Embedding replicas, 1 of each other service.

## 21. Limitations

- Evaluation: one run, LLM judge; human approval of the
  [review sheet](experiments/rag_evaluation/human_review.csv) is done (Rida and
  Khadija); the router was
  extended using failures seen on this set.
- Experiments: answer quality only for chunk size, on 5 questions; retrieval
  relevance is page-level.
- Load tests: short single runs with the load generator on the same machine;
  the real-LLM runs have only 4 and 10 requests.
- The full end-to-end suite passed 9 of 9 on 2026-12-10, one run. An earlier 8
  of 9 was a spacing mismatch in the comparison check, not a wrong answer.
- One Qdrant node, one machine, no authentication or TLS, no alert delivery.
- OCR text has not been fully proofread.

## 22. Future improvements

Complete the per-configuration answer scoring on more questions; rank chunks
within retrieved pages; replace the router patterns with a classifier validated
on new questions; batch embedding requests; run Qdrant with three nodes; add
alert delivery and an alert for log ingestion failure; have a person complete the
check the A013 reference answer against its source.

## 23. Conclusion

The system answers factual policy questions accurately with checkable citations
and declines unrelated ones. It scales its stateless services and recovers from
the failures tested. Cross-document comparison and fuller parameter scoring
are the main open items.
