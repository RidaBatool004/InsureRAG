# InsureRAG Retrieval Evaluation

Dataset: `datasets/evaluation/evaluation_dataset.jsonl`

Total questions: 50

Metrics are calculated using manually specified document/page references. They are not semantic chunk relevance judgments.

Expanded neighboring contexts are excluded from primary ranking metrics.

| Experiment | Mode | Top K | Candidates | Hit Rate | MRR | Precision | Page Recall | Avg Latency (ms) | Failures |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| E1 | advanced | 5 | 20 | 0.9250 | 0.8542 | 0.3950 | 0.8375 | 28.6132 | 0 |
| E2 | advanced | 3 | 20 | 0.9250 | 0.8542 | 0.5250 | 0.8250 | 25.9337 | 0 |
| E3 | advanced | 10 | 20 | 0.9500 | 0.8583 | 0.3050 | 0.8625 | 26.6605 | 0 |
| E4 | advanced | 5 | 10 | 0.9500 | 0.8321 | 0.3950 | 0.8625 | 18.1585 | 0 |
| E5 | advanced | 5 | 40 | 0.9500 | 0.8396 | 0.4000 | 0.8625 | 37.3870 | 0 |
| E6 | dense | 5 | 5 | 0.9000 | 0.8021 | 0.3600 | 0.8375 | 2.9655 | 0 |
| E7 | advanced | 5 | 20 | 0.9250 | 0.8542 | 0.3950 | 0.8375 | 16.8784 | 0 |

## Interpretation

- Hit Rate@K measures whether at least one expected page reference appears in the primary results.
- MRR@K measures the reciprocal rank of the first matching page reference.
- Precision@K measures the fraction of primary result chunks matching an expected page reference.
- Page-reference Recall measures the proportion of expected document/page pairs retrieved.
- Latency is measured per retrieval request.
- Unanswerable and irrelevant questions are retained in the results but excluded from reference-ranking metrics.
- This retrieval benchmark does not measure generation faithfulness, answer correctness, or abstention accuracy.

## Experiment configurations

- **E1**: advanced, top_k=5, candidate_k=20, neighbors=True, max_contexts=8.
- **E2**: advanced, top_k=3, candidate_k=20, neighbors=True, max_contexts=8.
- **E3**: advanced, top_k=10, candidate_k=20, neighbors=True, max_contexts=10.
- **E4**: advanced, top_k=5, candidate_k=10, neighbors=True, max_contexts=8.
- **E5**: advanced, top_k=5, candidate_k=40, neighbors=True, max_contexts=8.
- **E6**: dense, top_k=5, candidate_k=5, neighbors=False, max_contexts=5.
- **E7**: advanced, top_k=5, candidate_k=20, neighbors=False, max_contexts=5.
