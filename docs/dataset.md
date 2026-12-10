# InsureRAG Dataset Documentation

## 1. Introduction

The InsureRAG dataset consists of insurance policy PDF documents used to develop and evaluate the question-answering system.

The documents contain policy terms, coverage details, exclusions, conditions, benefits and structured tables. The system processes this information to support semantic retrieval and context-grounded answer generation.

## 2. Source Documents

The project uses five insurance policy documents:

| No. | Document Category | Format |
|---|---|---|
| 1 | Domestic Travel Insurance | PDF |
| 2 | Home Insurance | PDF |
| 3 | Motor Insurance | PDF |
| 4 | Personal Accident Insurance | PDF |
| 5 | International Travel Insurance | PDF |

The documents contain a total of 62 pages.

## 3. Document Processing

The documents are processed through the Ingestion service.

The processing workflow includes:

1. Reading the uploaded PDF.
2. Extracting textual content.
3. Extracting structured table information.
4. Dividing the extracted information into chunks.
5. Generating embeddings for the chunks.
6. Storing vectors and metadata in Qdrant.

The processing pipeline is designed to preserve relevant document information and page references for retrieval and citation.

## 4. Indexed Dataset Statistics

The data-pipeline acceptance test verified the following document and chunk coverage:

| Document | Indexed Chunks |
|---|---:|
| Domestic Travel Insurance | 53 |
| Home Insurance | 39 |
| Motor Insurance | 24 |
| Personal Accident Insurance | 10 |
| International Travel Insurance | 153 |
| **Total** | **279** |

The acceptance test also verified 121 structured table chunks.

These statistics represent the indexed content verified during the acceptance test.

## 5. Vector Database

Qdrant is used as the vector database.

The application uses the following collection:

`insurance_policies_v1`

The collection stores document vectors and associated metadata required for semantic retrieval.

The metadata supports:

- Source document identification.
- Page-level references.
- Retrieval of relevant policy content.
- Citation generation.

The existing Qdrant data is stored using a persistent Docker volume named:

`qdrant_dev_data`

The name can be changed with `QDRANT_VOLUME` in `.env`, for an index held in
another volume. A missing volume is created empty on first start.

This allows indexed information to remain available across routine container restarts.

## 6. Embedding Model

The configured embedding model is:

`BAAI/bge-small-en-v1.5`

The model is used to generate vector representations of document chunks and user questions.

These representations allow the Retrieval service to identify semantically relevant information.

## 7. Evaluation Dataset

The project includes a separate evaluation dataset containing 50 questions.

The questions are designed to evaluate different aspects of the RAG system, including:

- General policy questions.
- Coverage-related questions.
- Exclusion-related questions.
- Questions involving structured policy tables.
- Questions requiring comparisons.
- Questions that should be answered through retrieved evidence.
- Unanswerable questions.
- Irrelevant questions.

The evaluation dataset also contains reference information used to validate the questions and their expected source ranges.

## 8. Dataset Validation

The evaluation dataset is validated through:

```bash
uv run python evaluation/validate_dataset.py
```

The validation checks include:

- Dataset structure.
- Question distribution.
- Unique question identifiers.
- Reference ranges.
- Answerability information.

The validation completed successfully for the 50-question dataset.

Human review and sign-off are separate from structural validation. A successful validation does not independently establish that every reference answer is factually correct.

## 9. Data-Pipeline Acceptance Testing

The data-pipeline acceptance test verifies important ingestion and retrieval operations.

Run the test using:

```bash
QUERY_EMBEDDING_URL=http://localhost:8005 \
uv run --group rag python scripts/test_data_pipeline_acceptance.py
```

The acceptance test verified:

| Test | Result |
|---|---|
| Dataset integrity | PASS |
| Document coverage | PASS |
| Structured table coverage | PASS |
| Service readiness | PASS |
| Duplicate document prevention | PASS |
| Invalid PDF handling | PASS |
| Advanced retrieval API | PASS |
| Prometheus metrics | PASS |

**Overall Result: 8/8 tests passed.**

## 10. Duplicate Document Handling

The ingestion pipeline checks whether a document has already been indexed.

When a duplicate document is submitted, the service identifies it and prevents duplicate indexing.

During acceptance testing:

- Existing vector points before upload: 279.
- Existing vector points after duplicate upload: 279.
- Document status: `duplicate`.
- Newly indexed chunks: 0.

This confirms that the duplicate upload did not increase the indexed point count.

## 11. Invalid Document Handling

The acceptance test also submitted an invalid PDF.

The service returned HTTP 400 and remained operational.

The existing Qdrant point count remained unchanged.

This verifies that invalid document input is rejected without disrupting the existing indexed dataset.

## 12. Dataset Limitations

The current dataset has several limitations:

- It contains only five insurance policy documents.
- The number of evaluation questions is limited.
- Some complex policy comparisons require better retrieval and context selection.
- Table extraction quality can affect answers involving numerical values.
- Further human review is required to establish the quality of all reference answers.

## 13. Future Improvements

Potential improvements include:

- Adding more insurance policy documents.
- Expanding the evaluation dataset.
- Improving table extraction.
- Increasing coverage of complex comparison questions.
- Reviewing reference answers with human evaluators.
- Adding more difficult questions to test retrieval robustness.

## 14. Conclusion

The dataset provides the source material for developing and evaluating InsureRAG.

The five policy documents, structured table chunks and 50-question evaluation dataset provide a foundation for testing document ingestion, semantic retrieval and answer generation.