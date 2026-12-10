# Integration verification

2026-12-08, branch `integration/rag-v1`, Ubuntu laptop (6.7 GB RAM, CPU only).
Index restored from the data pipeline's snapshot (279 points, 121 table rows).

| Command / check | Result |
|---|---|
| `pytest tests/unit/test_retrieval_contract.py -v` | 5 passed |
| `pytest -q` (all unit tests, `rag` group) | 66 passed, 0 failed |
| `scripts.test_data_pipeline_acceptance` | 8 passed, 0 failed (`data_pipeline_acceptance_integration.json`) |
| `scripts.test_end_to_end` | **8 passed, 1 failed** (`end_to_end.json`) |
| Fresh upload of the scanned motor PDF into a throwaway collection | 422 without review override; 24 chunks with it; `duplicate` on repeat; correct cited answer |
| `python -m compileall -q services/` | clean |
| `ruff check .` | 56 findings, the same number as before integration (not fixed) |
| `validate_evaluation.py` | 25 questions valid |
| `docker compose config`, `promtool check` and `test rules` | valid, passed |
| Prometheus targets | 8 of 8 up |

**Failure:** the arm-loss comparison abstains because the international policy's
arm rows are not selected. See `../../deployment.md`, known limitations.

**Retrieval coverage:** for the 20 answerable questions in `member_b.jsonl`,
all cited pages were retrieved for 15, in both dense and advanced mode. This
measures retrieval only, on a small set, not answer quality.

**Not verified:** the web page was not clicked through in a browser (its API
calls and script syntax were checked); type checking (none is configured);
rebuilding the index for all five PDFs from scratch.

**Warnings:** swap was full with all stacks running; no container was killed.
