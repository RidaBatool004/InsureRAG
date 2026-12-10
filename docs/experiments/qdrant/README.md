# Qdrant verification

Script: `scripts/verify_qdrant.py` · evidence: [results.json](results.json).

## Production collection (single node)

| Setting | Value |
|---|---|
| Image | `qdrant/qdrant:v1.15.5` |
| Collection | `insurance_policies_v1`, 279 points |
| Vectors | 384 dimensions, cosine distance |
| Shards / replication factor / write consistency | 1 / 1 / 1 |
| Payload | stored on disk |
| Storage | named volume mounted at `/qdrant/storage` |

| Check | Status | Result |
|---|---|---|
| Data persists across a restart | **demonstrated** | same point count, sample IDs and settings before and after |
| Health check | **demonstrated** | `/readyz`; dependants start after it passes |
| Sharding | **configurable, not used** | `QDRANT_SHARD_NUMBER`, applied only when ingestion creates a new collection |
| Replication | **configurable, not used** | `QDRANT_REPLICATION_FACTOR`; needs more than one node |

279 vectors need neither sharding nor replication. The existing collection was
not recreated or altered.

## Temporary two-node cluster

Separate containers, network and storage, removed after the test. A collection
with 2 shards, replication factor 2 and 200 random vectors:

| Check | Status | Result |
|---|---|---|
| Two peers form a cluster | **demonstrated** | 2 peers |
| Shards placed and replicated | **demonstrated** | each node holds an active copy of both shards |
| Reads with one node stopped | **demonstrated** | same count and same top 5 results |
| Writes with one node stopped | **not tested** | |
| Recovery of the stopped node | **not tested** | |

Two nodes show replication but are not a highly available cluster: Qdrant's
consensus needs a majority, so three nodes are needed to survive the loss of one
for cluster-level operations. Both nodes also ran on one machine.

## Reproduce

```bash
docker compose up -d
uv run python scripts/verify_qdrant.py
```

The script restarts the production Qdrant container once (a few seconds of
downtime). It never deletes a volume or writes to the production collection.
