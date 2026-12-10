import argparse

from qdrant_client import QdrantClient, models


parser = argparse.ArgumentParser()

parser.add_argument("document_id")

parser.add_argument(
    "--pages",
    nargs="+",
    type=int,
    default=None
)

args = parser.parse_args()


client = QdrantClient(
    url="http://localhost:6333",
    timeout=15
)

conditions = [
    models.FieldCondition(
        key="document_id",
        match=models.MatchValue(
            value=args.document_id
        )
    )
]

if args.pages:

    conditions.append(
        models.FieldCondition(
            key="page",
            match=models.MatchAny(
                any=args.pages
            )
        )
    )

query_filter = models.Filter(
    must=conditions
)

points = []

offset = None

while True:

    batch, offset = client.scroll(
        collection_name="insurance_policies_v1",
        scroll_filter=query_filter,
        limit=100,
        offset=offset,
        with_payload=True,
        with_vectors=False
    )

    points.extend(batch)

    if offset is None:
        break


points.sort(
    key=lambda point: (
        point.payload.get("page", 0),
        point.payload.get("chunk_index", 0)
    )
)

print("Document:", args.document_id)

print("Total chunks:", len(points))

for point in points:

    payload = point.payload

    print("\n" + "=" * 70)

    print("Page:", payload.get("page"))

    print("Chunk index:", payload.get("chunk_index"))

    print("Section:", payload.get("section"))

    print("Content type:", payload.get("content_type"))

    print("Requires review:", payload.get("requires_review"))

    print("Chunk ID:", point.id)

    print("\n" + payload.get("text", ""))


client.close()