"""Chunk size, chunk overlap and top-k experiments.

Each index is built in an in-memory Qdrant that exists only in this process, so
the production collection is never read or written. Parameters come from
docs/experiments/retrieval_experiments/config.json.

    uv run --group rag python evaluation/run_parameter_experiments.py retrieval
    uv run --group rag python evaluation/run_parameter_experiments.py context
    uv run --group rag python evaluation/run_parameter_experiments.py llm
    uv run --group rag python evaluation/run_parameter_experiments.py report

`--experiment A_chunk_size` limits `context` and `llm` to one experiment.
`retrieval` needs only the query-embedding service. `context` also needs a judge
API key. `llm` also needs the generation service in real mode. The last two are
resumable.
"""

import argparse
import csv
import hashlib
import json
import os
import resource
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from dotenv import load_dotenv

load_dotenv()
# Scanned pages use the extraction the production index was built from.
os.environ["USE_EXISTING_EXTRACTION"] = "true"

import httpx
import judge as judging
from qdrant_client import QdrantClient, models
from rag_metrics import mean, ratio

OUTPUT = ROOT / "docs/experiments/retrieval_experiments"
CONFIG = json.loads((OUTPUT / "config.json").read_text())
DATASET = ROOT / "datasets/evaluation/evaluation_dataset.jsonl"
EMBEDDING_URL = os.getenv("QUERY_EMBEDDING_URL", "http://localhost:8005")
GENERATION_URL = os.getenv("GENERATION_URL", "http://localhost:8004")
GENERATOR_TPM = int(os.getenv("GENERATOR_TPM", "8000"))
# The embedding model reads 512 tokens. Longer chunks are embedded in windows.
EMBEDDING_WINDOW = 500
COLLECTION = "experiment"


def questions():
    return [json.loads(x) for x in DATASET.read_text().splitlines() if x]


def configurations():
    """Unique configurations: the baseline with one parameter varied at a time."""
    seen = {}
    for name, experiment in CONFIG["experiments"].items():
        for value in experiment["values"]:
            config = {**CONFIG["baseline"], experiment["parameter"]: value}
            key = "size{chunk_size}_overlap{chunk_overlap_percent}_k{top_k}".format(
                **config)
            seen.setdefault(key, {**config, "experiments": []})
            seen[key]["experiments"].append(name)
    return seen


def embed_long(client, texts, tokenizer):
    """One vector per text; long texts are the weighted mean of their windows."""
    windows, owners, weights = [], [], []
    for index, text in enumerate(texts):
        offsets = tokenizer(text, add_special_tokens=False,
                            return_offsets_mapping=True)["offset_mapping"]
        for start in range(0, len(offsets), EMBEDDING_WINDOW):
            part = offsets[start:start + EMBEDDING_WINDOW]
            windows.append(text[part[0][0]:part[-1][1]])
            owners.append(index)
            weights.append(len(part))
    vectors = []
    for start in range(0, len(windows), 8):
        response = client.post(f"{EMBEDDING_URL}/embed", json={
            "texts": windows[start:start + 8], "input_type": "document"})
        response.raise_for_status()
        vectors.extend(response.json()["embeddings"])
    result = []
    for index in range(len(texts)):
        mine = [(v, w) for v, w, o in zip(vectors, weights, owners) if o == index]
        summed = [sum(v[d] * w for v, w in mine) for d in range(384)]
        norm = sum(x * x for x in summed) ** 0.5
        result.append([x / norm for x in summed])
    return result


def build_index(client, size, overlap_percent):
    """Chunk the corpus with the ingestion service's own code."""
    from transformers import AutoTokenizer

    from services.ingestion import main as ingestion

    tokenizer = AutoTokenizer.from_pretrained(CONFIG["embedding_model"])
    ingestion.SIZE = size
    ingestion.OVERLAP = round(size * overlap_percent / 100)
    items = []
    manifest = json.loads((ROOT / "datasets/manifest.json").read_text())
    for document in manifest["documents"]:
        path = ROOT / "datasets/raw" / document["filename"]
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        pages, tables, _ = ingestion.build_pages(
            path, document["filename"], digest, True)
        for page, text, method, review in pages:
            for index, value in enumerate(ingestion.split(text, tokenizer)):
                items.append({
                    "text": value, "document_id": document["document_id"],
                    "document_name": document["filename"], "page": page,
                    "section": "Policy wording", "chunk_index": index,
                    "content_type": "text", "extraction_method": method,
                    "requires_review": review, "manually_verified": False,
                })
        items.extend(ingestion.table_chunks(tables, document["document_id"], ""))
    for item in items:
        item.update(
            document_hash=item["document_id"], index_version="experiment")
        item["chunk_id"] = str(uuid.uuid5(uuid.NAMESPACE_URL, "{}:{}:{}:{}:{}".format(
            item["document_id"], item["page"], item["content_type"],
            item.get("table_id", ""), item["chunk_index"])))
    vectors = embed_long(client, [i["text"] for i in items], tokenizer)
    db = QdrantClient(":memory:")
    db.create_collection(COLLECTION, vectors_config=models.VectorParams(
        size=384, distance=models.Distance.COSINE))
    db.upsert(COLLECTION, points=[
        models.PointStruct(id=i["chunk_id"], vector=v, payload=i)
        for i, v in zip(items, vectors)])
    return db, len(items)


def retrieve(db, client, question, top_k):
    from services.retrieval.engine import retrieve_contexts
    from services.retrieval.schemas import Query

    start = time.perf_counter()
    response = client.post(f"{EMBEDDING_URL}/embed", json={
        "texts": [question], "input_type": "query"})
    response.raise_for_status()
    embedded = time.perf_counter()
    result = retrieve_contexts(db, COLLECTION, Query(
        vector=response.json()["embeddings"][0], question=question,
        top_k=top_k, candidate_k=max(20, top_k)))
    return result, {
        "embedding_ms": (embedded - start) * 1000,
        "retrieval_ms": (time.perf_counter() - embedded) * 1000,
    }


def pages_of(chunk):
    return {(chunk["document_id"], p)
            for p in (chunk.get("source_pages") or [chunk["page"]])}


def score(chunks, primary_count, expected):
    """Page-level retrieval metrics against the dataset's source references."""
    relevant = [bool(pages_of(c) & expected) for c in chunks]
    primary = relevant[:primary_count]
    first = next((i for i, flag in enumerate(primary, 1) if flag), None)
    found = set().union(*(pages_of(c) for c in chunks)) if chunks else set()
    return {
        "hit_rate": int(first is not None),
        "mrr": 1 / first if first else 0.0,
        "precision": ratio(relevant) or 0.0,
        "page_recall": len(found & expected) / len(expected),
    }


def indexes(client):
    """Build each (size, overlap) index once and yield its configurations."""
    groups = {}
    for key, config in configurations().items():
        groups.setdefault(
            (config["chunk_size"], config["chunk_overlap_percent"]), []
        ).append((key, config))
    for (size, overlap), members in groups.items():
        start = time.perf_counter()
        db, chunks = build_index(client, size, overlap)
        yield db, chunks, time.perf_counter() - start, members


def run_retrieval():
    answerable = [q for q in questions() if q["answerable"]]
    results = {}
    with httpx.Client(timeout=300) as client:
        for db, chunks, seconds, members in indexes(client):
            for key, config in members:
                rows = []
                for q in answerable:
                    result, timing = retrieve(
                        db, client, q["question"], config["top_k"])
                    contexts = result["chunks"]
                    expected = {(r["document_id"], r["page"])
                                for r in q["source_references"]}
                    rows.append({
                        "question_id": q["question_id"], "category": q["category"],
                        **score(contexts, result["primary_count"], expected),
                        "contexts": len(contexts),
                        "context_chars": sum(len(c["text"]) for c in contexts),
                        **timing,
                    })
                summary = {
                    name: mean(r[name] for r in rows) for name in (
                        "hit_rate", "mrr", "precision", "page_recall", "contexts",
                        "context_chars", "embedding_ms", "retrieval_ms")
                }
                summary.update(
                    indexed_chunks=chunks, index_build_seconds=round(seconds, 1),
                    questions=len(rows),
                    process_peak_rss_mb=resource.getrusage(
                        resource.RUSAGE_SELF).ru_maxrss // 1024)
                results[key] = {"config": config, "summary": summary, "rows": rows}
                print(key, {k: round(v, 3) for k, v in summary.items()}, flush=True)
    (OUTPUT / "retrieval_results.json").write_text(
        json.dumps(results, indent=2) + "\n")


def llm_cache():
    path = OUTPUT / "llm_results.jsonl"
    if not path.exists():
        return {}
    return {(r["config"], r["question_id"]): r
            for r in map(json.loads, path.read_text().splitlines())}


def selected(members, experiment):
    """The configurations of one experiment, or all of them."""
    return [(key, config) for key, config in members
            if experiment is None or experiment in config["experiments"]]


def record_failure(key, question_id, step, error):
    """Keep failed requests, e.g. one too large for the provider, as data."""
    with (OUTPUT / "failures.jsonl").open("a") as file:
        file.write(json.dumps({
            "at": datetime.now(UTC).isoformat(), "config": key,
            "question_id": question_id, "step": step, "error": error}) + "\n")
    print(key, question_id, f"{step} failed: {error}", flush=True)


def run_llm(experiment=None):
    subset = [q for q in questions() if q["question_id"] in CONFIG["llm_subset"]]
    done = llm_cache()
    with httpx.Client(timeout=300) as client:
        built = [(db, members) for db, _, _, members in indexes(client)]
        # Question by question, as in run_context, so a quota stop still leaves
        # the configurations comparable.
        for q in subset:
            for db, members in built:
                for key, config in selected(members, experiment):
                    if (key, q["question_id"]) in done:
                        continue
                    result, timing = retrieve(
                        db, client, q["question"], config["top_k"])
                    contexts = result["chunks"]
                    for attempt in range(5):
                        response = client.post(f"{GENERATION_URL}/generate", json={
                            "question": q["question"], "contexts": contexts})
                        if response.status_code == 200:
                            break
                        time.sleep(30)
                    if response.status_code != 200:
                        record_failure(key, q["question_id"], "generation",
                                       f"HTTP {response.status_code}")
                        continue
                    answer = response.json()
                    if answer["simulated"]:
                        sys.exit("Generation is in mock mode.")
                    used = answer["input_tokens"] + answer["output_tokens"]
                    judging.pace(used, GENERATOR_TPM)
                    record = {
                        "config": key, "question_id": q["question_id"],
                        "abstained": answer["abstained"], "answer": answer["answer"],
                        "input_tokens": answer["input_tokens"],
                        "output_tokens": answer["output_tokens"],
                        "end_to_end_ms": sum(timing.values()) + answer["latency_ms"],
                        "metrics": {},
                    }
                    if answer["abstained"]:
                        record["metrics"] = {
                            "answer_relevancy": 0.0, "answer_correctness": 0.0}
                    else:
                        try:
                            graded = judging.judge(
                                client, q["question"], q["reference_answer"],
                                answer["answer"], contexts)
                        except judging.QuotaExhaustedError as error:
                            sys.exit(f"Judge quota exhausted; rerun later. {error}")
                        except (httpx.HTTPStatusError, RuntimeError) as error:
                            record_failure(key, q["question_id"], "judge",
                                           str(error).splitlines()[0])
                            continue
                        record["metrics"] = graded["metrics"]
                        judging.pace(graded["judge_tokens"])
                    with (OUTPUT / "llm_results.jsonl").open("a") as file:
                        file.write(json.dumps(record) + "\n")
                    print(key, q["question_id"], record["metrics"], flush=True)


def run_context(experiment=None):
    """Judge-scored context precision and recall, without generating answers."""
    subset = [q for q in questions() if q["question_id"] in CONFIG["llm_subset"]]
    path = OUTPUT / "context_results.jsonl"
    done = {(r["config"], r["question_id"]) for r in read_context()}
    with httpx.Client(timeout=300) as client:
        built = [(db, members) for db, _, _, members in indexes(client)]
        # Question by question, so a quota stop leaves every configuration
        # scored on the same questions.
        for q in subset:
            for db, members in built:
                for key, config in selected(members, experiment):
                    if (key, q["question_id"]) in done:
                        continue
                    result, _ = retrieve(
                        db, client, q["question"], config["top_k"])
                    try:
                        graded = judging.judge_contexts(
                            client, q["question"], q["reference_answer"],
                            result["chunks"])
                    except judging.QuotaExhaustedError as error:
                        sys.exit(f"Judge quota exhausted; rerun later. {error}")
                    except (httpx.HTTPStatusError, RuntimeError) as error:
                        record_failure(key, q["question_id"], "context judge",
                                       str(error).splitlines()[0])
                        continue
                    with path.open("a") as file:
                        file.write(json.dumps({
                            "config": key, "question_id": q["question_id"],
                            **graded}) + "\n")
                    print(key, q["question_id"], graded["metrics"], flush=True)
                    judging.pace(graded["judge_tokens"])


def read_context():
    path = OUTPUT / "context_results.jsonl"
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text().splitlines()]


def report():
    retrieval = json.loads((OUTPUT / "retrieval_results.json").read_text())
    cache = llm_cache()
    llm_names = ("answer_relevancy", "faithfulness", "context_precision",
                 "context_recall", "answer_correctness")
    judged = read_context()
    # Only questions scored for every scored configuration are comparable.
    common = set(CONFIG["llm_subset"])
    for key in {r["config"] for r in judged}:
        common &= {r["question_id"] for r in judged if r["config"] == key}
    answered = set(CONFIG["llm_subset"])
    for key in {config for config, _ in cache}:
        answered &= {q for config, q in cache if config == key}
    rows = []
    for key, entry in retrieval.items():
        context = [r["metrics"] for r in judged
                   if r["config"] == key and r["question_id"] in common]
        graded = [r for (config, q), r in cache.items()
                  if config == key and q in answered]
        rows.append({
            "configuration": key,
            **{k: entry["config"][k] for k in CONFIG["baseline"]},
            **entry["summary"],
            "judged_questions": len(context),
            "judged_context_precision": mean(
                m["context_precision"] for m in context),
            "judged_context_recall": mean(m["context_recall"] for m in context),
            "llm_questions": len(graded),
            **{m: mean(r["metrics"].get(m) for r in graded) for m in llm_names},
            "end_to_end_ms": mean(r["end_to_end_ms"] for r in graded),
            "input_tokens": mean(r["input_tokens"] for r in graded),
        })
    with (OUTPUT / "summary.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    def cell(value):
        if value is None:
            return "–"
        return f"{value:.0f}" if value >= 20 else f"{value:.3f}"

    by_key = {r["configuration"]: r for r in rows}
    sections = []
    for name, experiment in CONFIG["experiments"].items():
        parameter = experiment["parameter"]
        members = [by_key[k] for k, c in configurations().items()
                   if name in c["experiments"] and k in by_key]
        members.sort(key=lambda r: r[parameter])
        for title, columns in (
            (f"retrieval, all {members[0]['questions']} answerable questions",
             ("indexed_chunks", "hit_rate", "mrr", "precision", "page_recall",
              "contexts", "context_chars", "retrieval_ms", "embedding_ms")),
            ("judge-scored context quality, fixed subset",
             ("judged_questions", "judged_context_precision",
              "judged_context_recall")),
            ("answer quality, fixed LLM subset",
             ("llm_questions", *llm_names, "input_tokens", "end_to_end_ms")),
        ):
            if title.startswith("answer") and not cache:
                continue
            sections += [
                f"## {name}: {title}", "",
                f"| {parameter} | " + " | ".join(columns) + " |",
                "|---:|" + "---:|" * len(columns),
                *[f"| {r[parameter]} | " + " | ".join(
                    str(r[c]) if c in (
                        "llm_questions", "judged_questions", "indexed_chunks")
                    else cell(r[c]) for c in columns) + " |" for r in members],
                "",
            ]
        draw(name, parameter, members)
        sections += [f"![{name}]({name}.svg)", ""]
    (OUTPUT / "tables.md").write_text(
        "# Parameter experiment tables\n\n" + "\n".join(sections))
    print("\n".join(sections))


def draw(name, parameter, rows):
    """Grouped bar chart as plain SVG, so no plotting library is needed."""
    series = [("hit_rate", "#2a6f97"), ("page_recall", "#52a675"),
              ("mrr", "#e0a458"), ("precision", "#a44a3f")]
    width, height, left, bottom = 640, 360, 50, 60
    plot = height - bottom - 40
    group = (width - left - 20) / len(rows)
    bar = group * 0.8 / len(series)
    parts = [
        (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        'font-family="sans-serif" font-size="12">'),
        f'<rect width="{width}" height="{height}" fill="white"/>',
        (f'<text x="{left}" y="20" font-size="15">{name}: retrieval metrics by '
        f'{parameter}</text>'),
    ]
    for tick in (0, 0.25, 0.5, 0.75, 1.0):
        y = height - bottom - plot * tick
        parts.append(f'<line x1="{left}" y1="{y}" x2="{width - 20}" y2="{y}" '
                     'stroke="#ddd"/>')
        parts.append(f'<text x="{left - 8}" y="{y + 4}" text-anchor="end">{tick}</text>')
    for i, row in enumerate(rows):
        x0 = left + i * group + group * 0.1
        for j, (metric, colour) in enumerate(series):
            h = plot * row[metric]
            parts.append(
                f'<rect x="{x0 + j * bar:.1f}" y="{height - bottom - h:.1f}" '
                f'width="{bar - 2:.1f}" height="{h:.1f}" fill="{colour}"/>')
            parts.append(
                f'<text x="{x0 + j * bar + bar / 2:.1f}" y="{height - bottom - h - 3:.1f}" '
                f'text-anchor="middle" font-size="10">{row[metric]:.2f}</text>')
        parts.append(f'<text x="{x0 + group * 0.4:.1f}" y="{height - bottom + 18}" '
                     f'text-anchor="middle">{parameter}={row[parameter]}</text>')
    for j, (metric, colour) in enumerate(series):
        x = left + j * 130
        parts.append(f'<rect x="{x}" y="{height - 20}" width="12" height="12" '
                     f'fill="{colour}"/><text x="{x + 17}" y="{height - 10}">{metric}</text>')
    (OUTPUT / f"{name}.svg").write_text("".join(parts) + "</svg>\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("step", choices=["retrieval", "context", "llm", "report"])
    parser.add_argument("--experiment", choices=list(CONFIG["experiments"]),
                        help="limit context or llm to one experiment")
    args = parser.parse_args()
    if args.step in ("context", "llm"):
        {"context": run_context, "llm": run_llm}[args.step](args.experiment)
    else:
        {"retrieval": run_retrieval, "report": report}[args.step]()
