FROM python:3.12-slim
WORKDIR /app
COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /uvx /bin/
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev --group rag --no-install-project
# HTTPS: some networks answer 403 to apt over plain HTTP.
RUN sed -i 's|http://|https://|g' /etc/apt/sources.list.d/debian.sources && apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng libglib2.0-0 && rm -rf /var/lib/apt/lists/*
COPY services/ingestion /app/services/ingestion
COPY datasets/manifest.json /app/datasets/manifest.json
COPY datasets/structured /app/datasets/structured
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 HF_HOME=/model-cache OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OMP_THREAD_LIMIT=2 TOKENIZERS_PARALLELISM=false
EXPOSE 8000
CMD ["uvicorn", "services.ingestion.main:app", "--host", "0.0.0.0", "--port", "8000"]
