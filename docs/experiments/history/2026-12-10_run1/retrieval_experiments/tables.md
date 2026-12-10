# Parameter experiment tables

## A_chunk_size: retrieval, all 40 answerable questions

| chunk_size | indexed_chunks | hit_rate | mrr | precision | page_recall | contexts | context_chars | retrieval_ms | embedding_ms |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 256 | 279 | 0.950 | 0.822 | 0.433 | 0.938 | 7.550 | 9374 | 19.335 | 30 |
| 512 | 216 | 0.975 | 0.838 | 0.365 | 0.963 | 6.925 | 15286 | 22 | 30 |
| 1024 | 188 | 0.975 | 0.833 | 0.344 | 0.963 | 6.050 | 19174 | 23 | 30 |

## A_chunk_size: judge-scored context quality, fixed subset

| chunk_size | judged_questions | judged_context_precision | judged_context_recall |
|---:|---:|---:|---:|
| 256 | 5 | 0.698 | 0.900 |
| 512 | 0 | – | – |
| 1024 | 0 | – | – |

![A_chunk_size](A_chunk_size.svg)

## B_chunk_overlap: retrieval, all 40 answerable questions

| chunk_overlap_percent | indexed_chunks | hit_rate | mrr | precision | page_recall | contexts | context_chars | retrieval_ms | embedding_ms |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 272 | 0.950 | 0.856 | 0.402 | 0.938 | 7.450 | 9326 | 18.919 | 31 |
| 10 | 279 | 0.950 | 0.822 | 0.433 | 0.938 | 7.550 | 9374 | 19.335 | 30 |
| 20 | 289 | 0.950 | 0.846 | 0.424 | 0.938 | 7.500 | 9508 | 20 | 32 |

## B_chunk_overlap: judge-scored context quality, fixed subset

| chunk_overlap_percent | judged_questions | judged_context_precision | judged_context_recall |
|---:|---:|---:|---:|
| 0 | 5 | 0.710 | 1.000 |
| 10 | 5 | 0.698 | 0.900 |
| 20 | 5 | 0.717 | 0.900 |

![B_chunk_overlap](B_chunk_overlap.svg)

## C_top_k: retrieval, all 40 answerable questions

| top_k | indexed_chunks | hit_rate | mrr | precision | page_recall | contexts | context_chars | retrieval_ms | embedding_ms |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3 | 279 | 0.925 | 0.817 | 0.489 | 0.887 | 6.175 | 8083 | 18.748 | 30 |
| 5 | 279 | 0.950 | 0.822 | 0.433 | 0.938 | 7.550 | 9374 | 19.335 | 30 |
| 10 | 279 | 0.950 | 0.822 | 0.330 | 0.938 | 10.400 | 11942 | 19.018 | 30 |

## C_top_k: judge-scored context quality, fixed subset

| top_k | judged_questions | judged_context_precision | judged_context_recall |
|---:|---:|---:|---:|
| 3 | 5 | 0.660 | 0.900 |
| 5 | 5 | 0.698 | 0.900 |
| 10 | 5 | 0.698 | 0.933 |

![C_top_k](C_top_k.svg)
