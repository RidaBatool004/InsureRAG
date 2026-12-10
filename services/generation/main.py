from contextlib import asynccontextmanager
from time import perf_counter
from uuid import uuid4

import structlog

from fastapi import (
    FastAPI,
    HTTPException,
    Request,
    Response
)

from groq import (
    AsyncGroq,
    APITimeoutError,
    APIConnectionError,
    RateLimitError,
    APIStatusError
)

from prometheus_client import (
    Counter,
    Histogram,
    generate_latest,
    CONTENT_TYPE_LATEST
)

from .config import settings

from .schemas import (
    GenerationRequest,
    GenerationResponse
)

from .llm import generate_answer


structlog.configure(
    processors=[
        structlog.processors.TimeStamper(
            fmt="iso"
        ),
        structlog.processors.JSONRenderer()
    ]
)

logger = structlog.get_logger()


REQUESTS = Counter(
    "rag_generation_requests_total",
    "Generation requests",
    ["status", "mode"]
)

LATENCY = Histogram(
    "rag_generation_duration_seconds",
    "Generation request duration"
)

TOKENS = Counter(
    "rag_llm_tokens_total",
    "LLM tokens consumed",
    ["direction", "model"]
)

ABSTENTIONS = Counter(
    "rag_generation_abstentions_total",
    "Generation abstentions"
)


@asynccontextmanager
async def lifespan(app):

    app.state.client = None

    if settings.llm_mode == "real":

        if not settings.groq_api_key:

            raise RuntimeError(
                "GROQ_API_KEY missing"
            )

        app.state.client = AsyncGroq(
            api_key=settings.groq_api_key,
            timeout=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries
        )

    yield

    if app.state.client is not None:

        await app.state.client.close()


app = FastAPI(
    title="InsureRAG Generation Service",
    version="0.1.0",
    lifespan=lifespan
)


@app.get("/health/live")
async def liveness():

    return {
        "status": "alive",
        "service": "generation"
    }


@app.get("/health/ready")
async def readiness():

    if (
        settings.llm_mode == "real"
        and app.state.client is None
    ):

        raise HTTPException(
            status_code=503,
            detail="Generation service not ready"
        )

    return {
        "status": "ready",
        "mode": settings.llm_mode
    }


@app.get("/metrics")
async def metrics():

    return Response(
        content=generate_latest(),
        headers={
            "Content-Type": CONTENT_TYPE_LATEST
        }
    )


@app.post(
    "/generate",
    response_model=GenerationResponse
)
async def generate(
    body: GenerationRequest,
    request: Request
):

    start = perf_counter()

    request_id = (
        request.headers.get("X-Request-ID")
        or str(uuid4())
    )

    status = "error"

    try:

        result = await generate_answer(
            body,
            app.state.client
        )

        TOKENS.labels(
            "input",
            settings.groq_model
        ).inc(result.input_tokens)

        TOKENS.labels(
            "output",
            settings.groq_model
        ).inc(result.output_tokens)

        if result.abstained:
            ABSTENTIONS.inc()

        status = "success"

        logger.info(
            "generation_completed",
            service="generation",
            request_id=request_id,
            duration_ms=result.latency_ms,
            abstained=result.abstained,
            cited_chunk_ids=result.cited_chunk_ids,
            simulated=result.simulated
        )

        return result

    except APITimeoutError:

        logger.error(
            "llm_timeout",
            service="generation",
            request_id=request_id
        )

        raise HTTPException(
            status_code=504,
            detail="LLM request timed out"
        )

    except (RateLimitError, APIConnectionError):

        logger.error(
            "llm_unavailable",
            service="generation",
            request_id=request_id
        )

        raise HTTPException(
            status_code=503,
            detail="LLM temporarily unavailable"
        )

    except APIStatusError as error:

        logger.error(
            "llm_api_error",
            service="generation",
            request_id=request_id,
            upstream_status=error.status_code,
            upstream_error=str(error),
            upstream_body=error.response.text[:1500]
        )

        raise HTTPException(
            status_code=502,
            detail="LLM API failed"
        )

    except Exception as error:

        logger.error(
            "generation_failed",
            service="generation",
            request_id=request_id,
            error_type=type(error).__name__
        )

        raise HTTPException(
            status_code=502,
            detail="Generation failed"
        )

    finally:

        REQUESTS.labels(
            status,
            settings.llm_mode
        ).inc()

        LATENCY.observe(
            perf_counter() - start
        )