from qdrant_client import models

# Upper bound on primary results when a question names several policies.
MAX_COMPARISON_RESULTS = 12


def search_candidates(
    client,
    collection,
    vector,
    document_ids=None,
    candidate_k=20
):
    """
    Retrieve dense search candidates independently
    from each explicitly requested insurance policy.

    If no policy is specified, search the entire collection.
    """

    document_ids = document_ids or []

    groups = document_ids or [None]

    candidates = {}

    for document_id in groups:

        query_filter = None

        if document_id:

            query_filter = models.Filter(
                must=[
                    models.FieldCondition(
                        key="document_id",
                        match=models.MatchValue(
                            value=document_id
                        )
                    )
                ]
            )

        response = client.query_points(
            collection_name=collection,
            query=vector,
            query_filter=query_filter,
            limit=candidate_k,
            with_payload=True,
            with_vectors=False
        )

        for point in response.points:

            chunk_id = str(point.id)

            candidates[chunk_id] = {
                **point.payload,
                "chunk_id": chunk_id,
                "score": float(point.score)
            }

    return sorted(
        candidates.values(),
        key=lambda item: item["score"],
        reverse=True
    )


def select_balanced_results(
    ranked_candidates,
    document_ids,
    top_k=5,
    max_results=MAX_COMPARISON_RESULTS
):
    """
    Choose the primary results.

    A question about one policy (or none) takes the top_k best candidates.
    A comparison needs evidence from every policy it names, so each policy
    gets its own share of up to top_k results, within max_results in total.
    Results are interleaved by per-policy rank, so any truncation of the
    list still covers every policy.
    """
    document_ids = list(
        dict.fromkeys(document_ids or [])
    )
    if len(document_ids) <= 1:
        return ranked_candidates[:top_k]
    if top_k < len(document_ids):
        raise ValueError(
            "top_k is smaller than the requested policy count"
        )
    share = max(1, min(top_k, max_results // len(document_ids)))
    groups = [
        [
            candidate
            for candidate in ranked_candidates
            if candidate["document_id"] == document_id
        ][:share]
        for document_id in document_ids
    ]
    selected = [
        group[rank]
        for rank in range(share)
        for group in groups
        if rank < len(group)
    ]
    # A policy with few candidates leaves room: keep at least top_k results.
    seen = {candidate["chunk_id"] for candidate in selected}
    for candidate in ranked_candidates:
        if len(selected) >= top_k:
            break
        if (
            candidate["chunk_id"] not in seen
            and candidate["document_id"] in document_ids
        ):
            selected.append(candidate)
            seen.add(candidate["chunk_id"])
    return selected
