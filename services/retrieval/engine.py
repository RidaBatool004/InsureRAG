from time import perf_counter
from .candidate_search import (
    MAX_COMPARISON_RESULTS,
    search_candidates,
    select_balanced_results,
)
from .context_expander import expand_contexts
from .document_router import comparison_subject, detect_documents
from .reranker import rerank


class RetrievalInputError(ValueError):
    pass


def retrieve_contexts(client, collection, body):
    timings = dict(search=0.0, rerank=0.0, expansion=0.0)
    documents = detect_documents(body.question) if body.question else []
    if len(documents) > body.top_k:
        raise RetrievalInputError('top_k must cover each requested policy')
    start = perf_counter()
    candidates = search_candidates(
        client, collection, body.vector, documents,
        candidate_k=body.candidate_k if body.question else body.top_k,
    )
    timings['search'] = perf_counter() - start
    start = perf_counter()
    if body.question:
        ranking_question = (
            comparison_subject(body.question, documents)
            if len(documents) > 1 else body.question
        )
        ranked = rerank(ranking_question, candidates, top_k=len(candidates))
        ranked = select_balanced_results(
            ranked, documents, body.top_k,
            max_results=min(
                body.max_contexts or MAX_COMPARISON_RESULTS,
                MAX_COMPARISON_RESULTS,
            ),
        )
    else:
        ranked = candidates[:body.top_k]
    timings['rerank'] = perf_counter() - start
    start = perf_counter()
    if body.question and body.expand_neighbors:
        contexts = expand_contexts(
            client, collection, ranked, window=1,
            max_contexts=body.max_contexts or max(8, body.top_k, len(ranked)),
            max_anchors=3,
        )
    else:
        contexts = [{**chunk, 'retrieval_reason': 'primary'} for chunk in ranked]
    timings['expansion'] = perf_counter() - start
    # Do not expose unrelated payload fields; preserve provenance for citations.
    fields = ('chunk_id', 'document_id', 'document_name', 'page', 'section',
              'text', 'score', 'source_url', 'requires_review', 'manually_verified',
              'source_pages', 'content_type', 'chunk_index', 'table_id',
              'dense_score', 'lexical_score', 'numeric_score', 'phrase_score',
              'rerank_score', 'retrieval_reason', 'parent_chunk_id')
    chunks = [{key: c.get(key) for key in fields} for c in contexts]
    return dict(chunks=chunks, primary_count=len(ranked),
                candidate_count=len(candidates), routed_documents=documents,
                retrieval_mode='advanced' if body.question else 'dense',
                stage_latency_ms={k: v * 1000 for k, v in timings.items()})
