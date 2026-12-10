# Implementation audit

Requirement-by-requirement status of MLOps Assignment 03, as of 2026-12-10.

Status words: **Tested** (implemented and verified here), **Partial**,
**Not tested** (implemented, not executed), **Not implemented**.

## Application and reliability

| Requirement | Before this work | Work done (main files) | Verification | Status |
|---|---|---|---|---|
| Microservice RAG with citations and abstention | working | preserved | unit tests, evaluation | Tested |
| Cross-policy comparison | e2e check failing | per-policy result share, reranking on the subject, policy-name patterns (`services/retrieval/`), prompt rules | [comparison check](experiments/acceptance/comparison_check.json), unit tests, benchmarks | Tested; full e2e not rerun |
| Health checks | most services | Qdrant health check; dependants wait for it (`docker-compose.data.yml`) | Compose status | Tested |
| Timeouts and bounded retries | LLM client | connect-only retry in the Gateway (`services/gateway/main.py`) | reliability tests | Tested |
| Controlled errors, logging, request IDs | present | `retrieved_document_ids` logged | reliability tests, Loki query | Tested |
| Input validation | length limits | blank questions rejected | unit and reliability tests | Tested |
| Invalid and duplicate documents | present | none needed | reliability tests | Tested |
| Graceful shutdown | Uvicorn default | none | exit codes | Tested |

## Evaluation and experiments

| Requirement | Before | Work done | Verification | Status |
|---|---|---|---|---|
| 50-question dataset | present (AI reviewed) | answers re-checked against the pages | review | Partial: no human sign-off |
| Automated RAG evaluation | retrieval only | `evaluation/run_rag_evaluation.py`, `judge.py`, `rag_metrics.py` | unit tests, live run | Partial: 44 of 50 collected (LLM daily quota) |
| Chunk size, overlap, top-k | top-k, retrieval only | `evaluation/run_parameter_experiments.py` | live run on in-memory indexes | Partial: page-level retrieval metrics for all; judged context metrics for 256-token settings only; no answer metrics (quota) |

## Scalability and operations

| Requirement | Before | Work done | Verification | Status |
|---|---|---|---|---|
| Load balancing and replicas under Compose | 1 replica (Kind only for more) | `docker-compose.scale.yml`, `infrastructure/loadbalancer/` | requests per replica | Tested |
| Load test, 1–100 users, 1/2/4 replicas (simulated LLM) | one mock experiment | `scripts/run_scaling_benchmarks.py` | live run | Tested |
| Load test with real LLM | none | same script, `real` mode | not run | Not tested (quota) |
| Qdrant persistence, sharding, replication | persistence | `scripts/verify_qdrant.py` | live run, temporary 2-node cluster | Tested |
| Metrics | most | DNS discovery of replicas | Prometheus | Tested |
| Seven dashboards | placeholders in two | panels added, placeholders removed, LLM cost | every query run against Prometheus | Tested; not reviewed visually |
| Alerts (3) | rules and tests | `ServiceUnavailable` covers all services and missing targets | `promtool` tests, live firing | Tested; no notifications |
| Alloy and Loki, request correlation | working | none needed | one request traced over four services | Tested |
| Reliability scenarios | none | `scripts/run_reliability_tests.py` | live run, [report](experiments/reliability/report.md) | Tested; two LLM scenarios covered by the evaluation instead |
| Documentation | basic | README, architecture, API, deployment, monitoring, load testing, report | review | Tested commands where stated |

## Constraints observed

- The production collection was only read and its container restarted; it holds
  279 points before and after.
- `docker compose down -v` was never run.
- No Kubernetes was added, no credentials were written to tracked files, and no
  commits or pushes were made.
