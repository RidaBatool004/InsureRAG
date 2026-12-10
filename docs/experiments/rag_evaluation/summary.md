# RAG evaluation summary

Generated 2026-12-10T09:09:30.723537+00:00 · generator `openai/gpt-oss-20b` · judge `openai/gpt-oss-120b`

Method and how to reproduce: [README.md](README.md). Causes of failures: [error_analysis.md](error_analysis.md).

## Coverage of this run

| Status | Questions |
|---|---:|
| correct_abstention | 10 |
| false_abstention | 3 |
| judged | 37 |

## Overall (answerable questions)

| scope | n | answer_relevancy | faithfulness | context_precision | context_recall | answer_correctness | latency ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| all answerable | 40 | 0.799 | 0.995 | 0.864 | 0.950 | 0.821 | 3771 |

## By category

| category | n | answer_relevancy | faithfulness | context_precision | context_recall | answer_correctness | latency ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| simple_factual | 15 | 0.904 | 1.000 | 0.934 | 1.000 | 0.938 | 2165 |
| complex_conditional | 10 | 0.738 | 1.000 | 0.775 | 1.000 | 0.806 | 4425 |
| cross_document | 10 | 0.666 | 1.000 | 0.829 | 0.896 | 0.688 | 6536 |
| exclusions | 5 | 0.874 | 0.960 | 0.867 | 0.800 | 0.761 | 1753 |

## Abstention (scored separately)

| Measure | Value |
|---|---:|
| answerable | 40 |
| false_abstentions | 3 |
| unanswerable_or_irrelevant | 10 |
| correct_abstentions | 10 |
| unsupported_answers | 0 |
| accuracy | 0.940 |

Page recall of retrieved contexts: 0.938. Latency p50 1873 ms, p95 10204 ms.

## Error analysis

Questions with a wrong abstention decision, correctness below 0.6 or faithfulness below 0.8:

| ID | Category | Status | Correctness | Faithfulness | Page recall |
|---|---|---|---:|---:|---:|
| A013 | complex_conditional | false_abstention | 0.00 | – | 1.00 |
| A020 | exclusions | judged | 0.54 | 1.00 | 1.00 |
| B015 | cross_document | false_abstention | 0.00 | – | 0.50 |
| B017 | cross_document | false_abstention | 0.00 | – | 1.00 |
| B018 | exclusions | judged | 0.41 | 0.80 | 0.00 |
