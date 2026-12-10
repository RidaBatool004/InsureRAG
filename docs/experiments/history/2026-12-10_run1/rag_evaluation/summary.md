# RAG evaluation summary

Generated 2026-12-10T07:58:03.773429+00:00 · generator `openai/gpt-oss-20b` · judge `openai/gpt-oss-120b`

Method and how to reproduce: [README.md](../../../rag_evaluation/README.md). Causes of failures: [error_analysis.md](../../../rag_evaluation/error_analysis.md).

## Coverage of this run

| Status | Questions |
|---|---:|
| correct_abstention | 9 |
| false_abstention | 3 |
| judged | 32 |
| not_collected | 6 |

## Overall (answerable questions)

| scope | n | answer_relevancy | faithfulness | context_precision | context_recall | answer_correctness | latency ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| all answerable | 35 | 0.793 | 0.994 | 0.862 | 0.943 | 0.817 | 4035 |

## By category

| category | n | answer_relevancy | faithfulness | context_precision | context_recall | answer_correctness | latency ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| simple_factual | 15 | 0.904 | 1.000 | 0.934 | 1.000 | 0.938 | 2165 |
| complex_conditional | 10 | 0.738 | 1.000 | 0.775 | 1.000 | 0.806 | 4425 |
| cross_document | 6 | 0.551 | 1.000 | 0.811 | 0.792 | 0.530 | 9563 |
| exclusions | 4 | 0.880 | 0.950 | 0.834 | 0.750 | 0.816 | 1784 |

## Abstention (scored separately)

| Measure | Value |
|---|---:|
| answerable | 35 |
| false_abstentions | 3 |
| unanswerable_or_irrelevant | 9 |
| correct_abstentions | 9 |
| unsupported_answers | 0 |
| accuracy | 0.932 |

Page recall of retrieved contexts: 0.929. Latency p50 1966 ms, p95 10204 ms.

## Error analysis

Questions with a wrong abstention decision, correctness below 0.6 or faithfulness below 0.8:

| ID | Category | Status | Correctness | Faithfulness | Page recall |
|---|---|---|---:|---:|---:|
| A013 | complex_conditional | false_abstention | 0.00 | – | 1.00 |
| A015 | cross_document | not_collected | – | – | – |
| A016 | cross_document | not_collected | – | – | – |
| A017 | cross_document | not_collected | – | – | – |
| A020 | exclusions | not_collected | – | – | – |
| A021 | unanswerable | not_collected | – | – | – |
| B014 | cross_document | not_collected | – | – | – |
| B015 | cross_document | false_abstention | 0.00 | – | 0.50 |
| B017 | cross_document | false_abstention | 0.00 | – | 1.00 |
| B018 | exclusions | judged | 0.41 | 0.80 | 0.00 |
