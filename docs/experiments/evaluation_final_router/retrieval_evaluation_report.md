# InsureRAG Retrieval Evaluation

Dataset: `datasets/evaluation/evaluation_dataset.jsonl`

Total questions: 50

Metrics are calculated using manually specified document/page references. They are not semantic chunk relevance judgments.

Expanded neighboring contexts are excluded from primary ranking metrics.

| Experiment | Mode | Top K | Candidates | Hit Rate | MRR | Precision | Page Recall | Avg Latency (ms) | Failures |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| E1 | advanced | 5 | 20 | 0.9500 | 0.8217 | 0.4200 | 0.9125 | 60.0857 | 0 |
| E2 | advanced | 3 | 20 | 0.9250 | 0.8167 | 0.5250 | 0.8750 | 60.1482 | 0 |
| E3 | advanced | 10 | 20 | 0.9500 | 0.8217 | 0.3350 | 0.9375 | 59.9337 | 0 |
| E4 | advanced | 5 | 10 | 0.9500 | 0.8375 | 0.4250 | 0.9250 | 46.3498 | 0 |
| E5 | advanced | 5 | 40 | 1.0000 | 0.8708 | 0.4250 | 0.9625 | 70.6649 | 0 |
| E6 | dense | 5 | 5 | 0.9000 | 0.8021 | 0.3600 | 0.8375 | 11.2917 | 0 |
| E7 | advanced | 5 | 20 | 0.9500 | 0.8217 | 0.4200 | 0.9125 | 31.5147 | 0 |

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
