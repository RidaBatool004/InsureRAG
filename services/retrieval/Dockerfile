FROM python:3.12-slim
WORKDIR /app
COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /uvx /bin/
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev --group rag --no-install-project
COPY services/retrieval /app/services/retrieval
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 HF_HOME=/model-cache OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OMP_THREAD_LIMIT=2 TOKENIZERS_PARALLELISM=false
EXPOSE 8000
CMD ["uvicorn", "services.retrieval.main:app", "--host", "0.0.0.0", "--port", "8000"]
