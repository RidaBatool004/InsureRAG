FROM python:3.12-slim

WORKDIR /app

COPY --from=ghcr.io/astral-sh/uv:0.13.12 \
    /uv /uvx /bin/

COPY pyproject.toml uv.lock .python-version ./

RUN uv sync --locked --no-dev \
    --no-install-project

COPY services/generation /app/services/generation

COPY services/__init__.py /app/services/__init__.py

ENV PATH="/app/.venv/bin:$PATH"

ENV PYTHONUNBUFFERED=1

EXPOSE 8000

CMD ["uvicorn", "services.generation.main:app", \
     "--host", "0.0.0.0", "--port", "8000"]