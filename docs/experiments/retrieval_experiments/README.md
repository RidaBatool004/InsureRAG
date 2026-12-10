# Chunk size, overlap and top-k experiments

Script: `evaluation/run_parameter_experiments.py` · settings:
[config.json](config.json) · tables and graphs: [tables.md](tables.md) · summary:
[summary.csv](summary.csv) · raw: [retrieval_results.json](retrieval_results.json),
`context_results.jsonl`, `llm_results.jsonl`, `failures.jsonl`.

## Method

- One parameter varied at a time from chunk size 256, overlap 10%, top-k 5.
- Each index is built with the ingestion service's own chunking code into an
  in-memory Qdrant. The production collection is neither read nor written.
- Retrieval uses the production retrieval code.
- Page-level metrics (hit rate, MRR, precision, page recall) on all 40
  answerable questions; no model judge.
- Judged context precision and recall on 5 questions.
- Answer quality for the three chunk sizes, generated and judged per
  configuration, on a subset of 8 questions listed in `config.json`.
- 1024-token chunks exceed the embedding model's 512-token input: their vector is
  the weighted mean of the windows.

## Findings

| Parameter | Effect |
|---|---|
| Chunk size 256 → 512 → 1024 | page recall 0.938 → 0.963 → 0.963; precision 0.433 → 0.344; context text +63% → +105% |
| Overlap 0 / 10 / 20% | page recall 0.938 in all three; MRR 0.856 / 0.822 / 0.846 |
| Top-k 3 / 5 / 10 | page recall 0.887 / 0.938 / 0.938; precision 0.489 / 0.433 / 0.330 |
| Retrieval time | 19–23 ms in all cases; query embedding about 30 ms |
| Memory | peak 396–429 MB for the experiment process |

Larger chunks cover more of each page, so part of their page recall gain is
mechanical.

## Answer quality by chunk size (partial)

| Chunk tokens | Answer relevancy | Faithfulness | Context precision | Context recall | Answer correctness | Input tokens | End-to-end ms |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 256 | 0.885 | 1.000 | 0.733 | 1.000 | 0.925 | 2,870 | 1,655 |
| 512 | 0.855 | 1.000 | 0.625 | 1.000 | 0.832 | 3,584 | 1,959 |
| 1024 | 0.885 | 1.000 | 0.800 | 1.000 | 0.892 | 4,185 | 1,812 |

The run was stopped by choice after 20 of 24 answers (run of 2026-12-10). The
table covers the 5 questions all three sizes answered (A001, A009, B001, B007,
B011). Two 1024-token requests failed with HTTP 502 (A014, A015) and are in
`failures.jsonl`; the upstream error was not recovered from the logs, so the
cause is unconfirmed. Those two are therefore outside the comparison, which may
flatter 1024. Five questions cannot separate these sizes on quality.

## Recommendation

**Chunk size 256, overlap 10%, top-k 5**, the current production setting.
Top-k 10 adds context without adding recall, top-k 3 loses recall, and larger
chunks buy 2.5 points of page recall for at least 63% more text sent to the LLM,
which is expensive under a tokens-per-minute limit. The partial answer scores
give no reason to change: 256 used the fewest input tokens and was at or near the
top on correctness. Overlap differences are within what 40 questions can resolve.

## Not done

- Answer metrics for the overlap and top-k settings.
- 4 of the 24 chunk-size answers: two not attempted (B016 at 512 and 1024), two
  failed.
- Judged context scores in the separate `context` step for 512 and 1024 tokens:
  the first scores were invalid (the judge prompt cut off 22% and 51% of the
  text) and were discarded.
- CPU use per configuration was not measured.

To finish when quota allows:

```bash
uv run --group rag python evaluation/run_parameter_experiments.py context
uv run --group rag python evaluation/run_parameter_experiments.py llm
uv run --group rag python evaluation/run_parameter_experiments.py report
```
