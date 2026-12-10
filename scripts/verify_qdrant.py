"""Verify Qdrant persistence, collection settings, sharding and replication.

The production collection is only read, and its container is only restarted.
Sharding and replication are demonstrated on a separate, temporary two-node
cluster with its own network and no volume, which is removed afterwards.

    uv run python scripts/verify_qdrant.py

Writes docs/experiments/qdrant/results.json.
"""

import json
import random
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/experiments/qdrant/results.json"
IMAGE = "qdrant/qdrant:v1.15.5"
PRODUCTION = "http://localhost:6333"
COLLECTION = "insurance_policies_v1"
NETWORK = "qdrant-verify"
NODES = {"qdrant-verify-1": "http://localhost:6401",
         "qdrant-verify-2": "http://localhost:6402"}
VECTOR = [1.0, 0.0, 0.0, 0.0]


def sh(*args, check=True):
    result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True,
                            check=False)
    if check and result.returncode:
        raise RuntimeError(f"{' '.join(args)}: {result.stderr[-500:]}")
    return result.stdout.strip()


def wait(function, timeout=90):
    end = time.time() + timeout
    while True:
        try:
            value = function()
            if value:
                return value
        except (httpx.HTTPError, KeyError):
            pass
        if time.time() > end:
            raise TimeoutError("condition not reached")
        time.sleep(1)


def call(method, url, **kwargs):
    response = httpx.request(method, url, timeout=30, **kwargs)
    response.raise_for_status()
    return response.json()["result"]


def production():
    base = f"{PRODUCTION}/collections/{COLLECTION}"

    def state():
        info = call("GET", base)
        first = call("POST", f"{base}/points/scroll", json={
            "limit": 3, "with_payload": False, "with_vector": False})
        return {"points": info["points_count"],
                "sample_ids": [p["id"] for p in first["points"]],
                "params": info["config"]["params"]}

    before = state()
    mounts = sh("docker", "inspect", "-f",
                "{{range .Mounts}}{{.Name}} -> {{.Destination}}{{end}}",
                "insurerag-qdrant-1")
    sh("docker", "compose", "restart", "qdrant")
    after = wait(state)
    return {"volume": mounts, "before_restart": before, "after_restart": after,
            "persisted": before == after}


def start_node(name, port, *command):
    sh("docker", "run", "-d", "--name", name, "--network", NETWORK,
       "-p", f"127.0.0.1:{port}:6333", "-e", "QDRANT__CLUSTER__ENABLED=true",
       "-m", "400m", IMAGE, "./qdrant", *command)


def cluster():
    first, second = NODES
    node1, _ = NODES.values()
    sh("docker", "network", "create", NETWORK)
    start_node(first, 6401, "--uri", f"http://{first}:6335")
    wait(lambda: httpx.get(f"{node1}/readyz", timeout=2).status_code == 200)
    start_node(second, 6402, "--bootstrap", f"http://{first}:6335",
               "--uri", f"http://{second}:6335")
    wait(lambda: len(call("GET", f"{node1}/cluster")["peers"]) == 2)

    url = f"{node1}/collections/verify"
    call("PUT", url, json={
        "vectors": {"size": 4, "distance": "Cosine"},
        "shard_number": 2, "replication_factor": 2})
    random.seed(0)
    call("PUT", f"{url}/points?wait=true", json={"points": [
        {"id": i, "vector": [random.random() for _ in range(4)]}
        for i in range(200)]})

    def shards():
        info = call("GET", f"{url}/cluster")
        every = info["local_shards"] + info["remote_shards"]
        if any(s["state"] != "Active" for s in every) or len(every) < 4:
            return None
        return {"shard_count": info["shard_count"],
                "local": [{k: s[k] for k in ("shard_id", "state")}
                          for s in info["local_shards"]],
                "remote": [{k: s[k] for k in ("shard_id", "state")}
                           for s in info["remote_shards"]]}

    placement = wait(shards)

    def search():
        found = call("POST", f"{url}/points/query",
                     json={"query": VECTOR, "limit": 5})["points"]
        count = call("POST", f"{url}/points/count", json={"exact": True})["count"]
        return {"count": count, "top_ids": [p["id"] for p in found]}

    healthy = search()
    sh("docker", "stop", second)
    one_node_down = wait(search)
    return {
        "peers": 2, "placement": placement, "with_both_nodes": healthy,
        "with_second_node_stopped": one_node_down,
        "reads_survived_node_loss": healthy == one_node_down,
    }


def cleanup():
    for name in NODES:
        sh("docker", "rm", "-f", "-v", name, check=False)
    sh("docker", "network", "rm", NETWORK, check=False)


def main():
    results = {"run_at": datetime.now(UTC).isoformat(), "image": IMAGE}
    results["production_single_node"] = production()
    cleanup()
    try:
        results["temporary_two_node_cluster"] = cluster()
    finally:
        cleanup()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(results, indent=2) + "\n")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
