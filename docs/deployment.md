# Running InsureRAG

## 1. Prerequisites

- Docker with Compose, and [uv](https://docs.astral.sh/uv/)
- About 10 GB of free disk for images
- A Groq API key for real answers

## 2. Configuration

```bash
cp .env.example .env     # first time only
```

Set `GROQ_API_KEY`, `LLM_MODE=real`, `PIPELINE_MODE=real` and keep
`QDRANT_COLLECTION=insurance_policies_v1`. Never commit `.env`.

## 3. Dataset

The five PDFs are not in Git. Put them in `datasets/raw/`; they must match the
SHA-256 values in `datasets/manifest.json`, otherwise table rows are not
attached and the acceptance test fails.

If you have the handover archive, `dataset-v1.tar.gz` holds the PDFs and the
OCR cache (extract it into a temporary folder and copy `datasets/raw` and
`datasets/processed` across).

```bash
mkdir -p datasets/processed/hybrid_extraction   # else Docker creates it as root
```

## 4. Start

```bash
docker compose -f docker-compose.data.yml -f docker-compose.application.yml up -d --build
```

The first start downloads the embedding model. Wait until this returns
`{"status":"ready","pipeline_mode":"real"}`:

```bash
curl http://localhost:8000/health/ready
```

Then fill the index **once**, by either method.

Restore a snapshot (fast; only into a collection that does not exist yet):

```bash
curl -X POST 'http://localhost:6333/collections/insurance_policies_v1/snapshots/upload?priority=snapshot' \
  -F 'snapshot=@/path/to/insurance_policies_v1-….snapshot'
```

Or index the PDFs (slower, runs OCR):

```bash
uv run python scripts/index_dataset.py
```

Open <http://localhost:8000>.

Stop without losing data: use the same two `-f` options with `stop`. Do not add
`-v` (deletes the index) or `--remove-orphans` (removes the other files'
containers).

## 5. Tests

```bash
uv sync --group rag                       # needed by the retrieval tests
uv run --group rag python -m pytest -q
uv run --group rag python -u -m scripts.test_data_pipeline_acceptance
uv run python -m scripts.test_end_to_end  # sends 6 questions to the LLM
uv run python scripts/validate_evaluation.py
uv run ruff check .
```

The two end-to-end scripts need the services running and the index filled.
Latest results: [experiments/acceptance/integration_report.md](experiments/acceptance/integration_report.md).

Query retrieval directly:

```bash
uv run python scripts/query_data.py "What is the maximum duration of an international insured trip?"
uv run python scripts/query_data.py --dense "…"
```

## 6. Troubleshooting

- **`apt-get` fails with 403 while building ingestion:** some networks block
  Debian over plain HTTP; the Dockerfile already uses HTTPS.
- **Package download times out during a build:** run the build again; finished
  layers are cached.
- **Memory:** the data, application and monitoring stacks plus a Kind cluster
  filled a 6.7 GB laptop including swap. Stop what you do not need.
- **Upload says pages need review:** expected for scanned pages. Tick the box
  on the page.

## 7. Known limitations

- **Comparisons can miss one policy's evidence.** Selection guarantees only one
  result per named policy. For the arm-loss comparison the one international
  result is a baggage clause, so the system abstains, although the arm rows
  (international pages 9 and 15) are indexed and among the candidates.
- Document routing matches fixed phrases. A question naming a policy type
  searches only that corpus policy, so other uploaded PDFs are excluded.
- Text chunks all carry the section name `Policy wording`.
- OCR text has not been manually verified.
- Uploads have no authentication. Keep the gateway on localhost.
- One upload at a time (others get HTTP 429). Re-uploading a scanned PDF runs
  OCR again before reporting `duplicate`.
- No automated answer-quality evaluation yet; `member_a.jsonl` is not available.
- The Kubernetes manifests cover only gateway and generation, in mock mode.
