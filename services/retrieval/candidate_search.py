from qdrant_client import models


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
    top_k=5
):
    """
    Preserve representation from each explicitly
    requested policy before filling remaining slots.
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

    selected = []

    seen = set()

    # Reserve one result per requested document.
    for document_id in document_ids:

        for candidate in ranked_candidates:

            if candidate["document_id"] == document_id:

                selected.append(candidate)

                seen.add(candidate["chunk_id"])

                break

    # Fill remaining slots according to ranking.
    for candidate in ranked_candidates:

        if len(selected) >= top_k:
            break

        if candidate["chunk_id"] not in seen:

            selected.append(candidate)

            seen.add(candidate["chunk_id"])

    return sorted(
        selected,
        key=lambda item: item.get(
            "rerank_score",
            item["score"]
        ),
        reverse=True
    )