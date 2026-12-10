# Chunk size, overlap and top-k experiments

Script: `evaluation/run_parameter_experiments.py` · settings:
[config.json](config.json) · tables and graphs: [tables.md](tables.md) · summary:
[summary.csv](summary.csv) · raw: [retrieval_results.json](retrieval_results.json),
`context_results.jsonl`.

## Method

- One parameter varied at a time from chunk size 256, overlap 10%, top-k 5.
- Each index is built with the ingestion service's own chunking code into an
  in-memory Qdrant. The production collection is neither read nor written.
- Retrieval uses the production retrieval code.
- Page-level metrics (hit rate, MRR, precision, page recall) on all 40
  answerable questions; no model judge.
- Judged context precision and recall on 5 questions.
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

## Recommendation

**Chunk size 256, overlap 10%, top-k 5**, the current production setting.
Top-k 10 adds context without adding recall, top-k 3 loses recall, and larger
chunks buy 2.5 points of page recall for at least 63% more text sent to the LLM,
which is expensive under a tokens-per-minute limit. Overlap differences are
within what 40 questions can resolve.

## Not done

- Answer relevancy, faithfulness, answer correctness and end-to-end latency per
  configuration: the LLM's daily token limit was used up.
- Judged context scores for 512 and 1024 tokens: the first scores were invalid
  (the judge prompt cut off 22% and 51% of the text) and were discarded.
- CPU use per configuration was not measured.

To finish when quota allows:

```bash
uv run --group rag python evaluation/run_parameter_experiments.py context
uv run --group rag python evaluation/run_parameter_experiments.py llm
uv run --group rag python evaluation/run_parameter_experiments.py report
```
