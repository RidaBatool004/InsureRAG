from qdrant_client import models


def fetch_neighbors(
    client,
    collection,
    chunk,
    window=1
):

    # Structured table rows are already
    # self-contained semantic records.
    if chunk.get("content_type") != "text":
        return []

    required_fields = (
        "document_id",
        "page",
        "chunk_index",
        "document_hash",
        "index_version"
    )

    if not all(
        field in chunk
        for field in required_fields
    ):
        return []

    current_index = chunk["chunk_index"]

    lower = max(
        0,
        current_index - window
    )

    upper = current_index + window

    query_filter = models.Filter(
        must=[
            models.FieldCondition(
                key="document_id",
                match=models.MatchValue(
                    value=chunk["document_id"]
                )
            ),

            models.FieldCondition(
                key="document_hash",
                match=models.MatchValue(
                    value=chunk["document_hash"]
                )
            ),

            models.FieldCondition(
                key="index_version",
                match=models.MatchValue(
                    value=chunk["index_version"]
                )
            ),

            models.FieldCondition(
                key="page",
                match=models.MatchValue(
                    value=chunk["page"]
                )
            ),

            models.FieldCondition(
                key="content_type",
                match=models.MatchValue(
                    value="text"
                )
            ),

            models.FieldCondition(
                key="chunk_index",
                range=models.Range(
                    gte=lower,
                    lte=upper
                )
            )
        ]
    )

    points, _ = client.scroll(
        collection_name=collection,
        scroll_filter=query_filter,
        limit=2 * window + 1,
        with_payload=True,
        with_vectors=False
    )

    neighbors = []

    for point in points:

        if str(point.id) == chunk["chunk_id"]:
            continue

        neighbors.append({
            **point.payload,

            "chunk_id": str(point.id),

            # No independent vector similarity
            # was calculated for this neighbor.
            "score": None,

            "retrieval_reason": "neighbor",

            "parent_chunk_id": chunk["chunk_id"]
        })

    neighbors.sort(
        key=lambda item: item["chunk_index"]
    )

    return neighbors


def expand_contexts(
    client,
    collection,
    ranked_chunks,
    window=1,
    max_contexts=8,
    max_anchors=3
):

    if len(ranked_chunks) > max_contexts:
        raise ValueError(
            "Context budget smaller than primary results"
        )

    expanded = []

    seen = set()

    def append_unique(chunk):

        chunk_id = chunk["chunk_id"]

        if chunk_id in seen:
            return

        if len(expanded) >= max_contexts:
            return

        expanded.append(chunk)

        seen.add(chunk_id)

    # Preserve primary retrieval results.
    for chunk in ranked_chunks:

        append_unique({
            **chunk,
            "retrieval_reason": "primary"
        })

    # Use remaining context budget for neighbors.
    for chunk in ranked_chunks[:max_anchors]:

        neighbors = fetch_neighbors(
            client=client,
            collection=collection,
            chunk=chunk,
            window=window
        )

        for neighbor in neighbors:
            append_unique(neighbor)

    return expanded