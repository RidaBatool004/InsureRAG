# Reliability and failure tests

Script: `scripts/run_reliability_tests.py` · results table: [report.md](report.md)
· raw: [results.json](results.json) · log excerpts: `logs/`.

```bash
docker compose up -d
uv run python scripts/run_reliability_tests.py                  # all scenarios
uv run python scripts/run_reliability_tests.py qdrant_down      # one scenario
```

| Scenario | Failure injected | LLM |
|---|---|---|
| input_validation | empty, blank, oversized and missing question | none |
| irrelevant_question | question unrelated to insurance | real |
| missing_context | insurance topic absent from the corpus | real |
| invalid_pdf | non-PDF content, corrupt PDF, wrong extension | none |
| duplicate_pdf | same file twice, into a temporary collection | none |
| llm_unavailable | invalid API key, then Generation stopped | real |
| high_concurrency | 100 simultaneous requests | simulated |
| replica_failure | one of two Query Embedding replicas killed under traffic | simulated |
| graceful_shutdown | SIGTERM to Gateway, Retrieval, Generation | none |
| qdrant_down | Qdrant stopped, alert observed, restarted | none |

All ten scenarios have been run: 31 of 31 checks passed. `irrelevant_question`
and `missing_context` were added on 2026-12-10, after the first run, and both
were declined with no citations by the real model.

The scripts stop and reconfigure containers and then restore them. They never
delete a volume or write to the production collection.

## Limitations

- Each scenario was run on one laptop, usually once; these are behaviour checks,
  not availability statistics.
- `high_concurrency` and `replica_failure` simulate the LLM, so they say nothing
  about the provider under load.
- Replica failure was tested for Query Embedding only. Requests in flight on the
  killed replica can fail, because a request that reached a server is not resent.
- `graceful_shutdown` checks clean exit codes, not that a long request in flight
  completes.
- Not tested: disk full, memory exhaustion, network partitions, Loki or
  Prometheus failure, loss of the Qdrant volume and restore from backup.
