from contextlib import asynccontextmanager
from pathlib import Path
from time import perf_counter
from typing import Annotated
from uuid import uuid4

import httpx
import structlog

from fastapi import (
    FastAPI,
    File,
    Form,
    HTTPException,
    Request,
    Response,
    UploadFile
)

from fastapi.responses import FileResponse

from prometheus_client import (
    Counter,
    Histogram,
    generate_latest,
    CONTENT_TYPE_LATEST
)

from .config import settings

from .schemas import (
    QueryRequest,
    QueryResponse,
    Citation,
    RetrievedContext,
    Usage
)

from .clients import (
    embed_query,
    retrieve_contexts,
    generate_response,
    ingest_document
)

from .mock_data import (
    retrieve_mock_contexts
)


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
    "rag_gateway_requests_total",
    "Gateway query requests",
    ["status", "mode"]
)

LATENCY = Histogram(
    "rag_query_duration_seconds",
    "End-to-end query latency",
    buckets=(
        0.1, 0.25, 0.5, 1,
        2, 3, 5, 10, 20, 30,
        60, 120, 240
    )
)

RETRIEVED = Histogram(
    "rag_retrieved_chunks",
    "Number of retrieved chunks",
    buckets=(0, 1, 3, 5, 10, 20)
)

ABSTENTIONS = Counter(
    "rag_gateway_abstentions_total",
    "Query abstentions"
)


@asynccontextmanager
async def lifespan(app):

    # retries covers failed connections only, so a request is never sent
    # twice: it lets a call move on while a replica is restarting.
    async with httpx.AsyncClient(
        timeout=settings.upstream_timeout_seconds,
        transport=httpx.AsyncHTTPTransport(retries=2)
    ) as client:

        app.state.http_client = client

        yield


app = FastAPI(
    title="InsureRAG API Gateway",
    version="0.1.0",
    lifespan=lifespan
)


@app.get("/health/live")
async def liveness():

    return {
        "status": "alive",
        "service": "gateway"
    }


@app.get("/health/ready")
async def readiness():

    dependencies = [
        settings.generation_url
    ]

    if settings.pipeline_mode == "real":

        dependencies.extend([
            settings.query_embedding_url,
            settings.retrieval_url
        ])

    try:

        for dependency in dependencies:

            response = await (
                app.state.http_client.get(
                    dependency + "/health/ready",
                    timeout=2
                )
            )

            response.raise_for_status()

    except httpx.HTTPError:

        raise HTTPException(
            status_code=503,
            detail="Downstream service unavailable"
        )

    return {
        "status": "ready",
        "pipeline_mode": settings.pipeline_mode
    }


@app.get("/metrics")
async def metrics():

    return Response(
        content=generate_latest(),
        headers={
            "Content-Type": CONTENT_TYPE_LATEST
        }
    )


@app.get("/")
async def homepage():

    frontend = Path("frontend/index.html")

    if frontend.exists():

        return FileResponse(frontend)

    return {
        "message": "InsureRAG API Gateway"
    }


@app.post(
    "/api/v1/query",
    response_model=QueryResponse
)
async def query(
    body: QueryRequest,
    request: Request,
    response: Response
):

    start = perf_counter()

    request_id = str(uuid4())

    response.headers["X-Request-ID"] = (
        request_id
    )

    client = request.app.state.http_client

    status = "error"

    try:

        if settings.pipeline_mode == "mock":

            contexts = retrieve_mock_contexts(
                body.question
            )

        else:

            vector = await embed_query(
                client,
                body.question,
                request_id
            )

            contexts = await retrieve_contexts(
                client,
                vector,
                request_id,
                body.question
            )

        RETRIEVED.observe(
            len(contexts)
        )

        generated = await generate_response(
            client,
            body.question,
            contexts,
            request_id
        )

        chunk_map = {
            chunk["chunk_id"]: chunk
            for chunk in contexts
        }

        citations = []

        citation_ids = generated[
            "cited_chunk_ids"
        ]

        invalid_ids = any(
            chunk_id not in chunk_map
            for chunk_id in citation_ids
        )

        abstained = (
            generated["abstained"]
            or invalid_ids
            or not citation_ids
        )

        if not abstained:

            for chunk_id in dict.fromkeys(
                citation_ids
            ):

                chunk = chunk_map[chunk_id]

                citations.append(
                    Citation(
                        chunk_id=chunk_id,
                        document_id=chunk[
                            "document_id"
                        ],
                        document_name=chunk[
                            "document_name"
                        ],
                        page=chunk["page"],
                        section=chunk.get(
                            "section"
                        ),
                        source_url=chunk.get(
                            "source_url"
                        )
                    )
                )

        answer = generated["answer"]

        if abstained:

            ABSTENTIONS.inc()

            answer = (
                "The available insurance policies "
                "do not provide sufficient "
                "information to answer this question."
            )

        elapsed = (
            perf_counter() - start
        ) * 1000

        simulated = (
            settings.pipeline_mode == "mock"
            or generated.get(
                "simulated",
                False
            )
        )

        status = "success"

        logger.info(
            "query_completed",
            service="gateway",
            request_id=request_id,
            duration_ms=elapsed,
            retrieved_count=len(contexts),
            retrieved_chunk_ids=list(chunk_map),
            retrieved_document_ids=sorted(
                {chunk["document_id"] for chunk in contexts}
            ),
            abstained=abstained,
            simulated=simulated
        )

        return QueryResponse(
            request_id=request_id,
            question=body.question,
            answer=answer,
            abstained=abstained,
            citations=citations,
            latency_ms=elapsed,
            retrieved_count=len(contexts),
            simulated=simulated,
            pipeline_mode=settings.pipeline_mode,
            contexts=[
                RetrievedContext(**{
                    key: chunk[key]
                    for key in RetrievedContext.model_fields
                })
                for chunk in contexts
            ] if body.include_contexts else None,
            usage=Usage(
                input_tokens=generated.get("input_tokens", 0),
                output_tokens=generated.get("output_tokens", 0)
            ) if body.include_contexts else None
        )

    except httpx.TimeoutException:

        logger.error(
            "upstream_timeout",
            request_id=request_id,
            service="gateway"
        )

        raise HTTPException(
            status_code=504,
            detail="Downstream service timed out"
        )

    except httpx.HTTPStatusError as error:

        upstream_status = (
            error.response.status_code
        )

        logger.error(
            "upstream_error",
            request_id=request_id,
            service="gateway",
            upstream_status=upstream_status
        )

        status_code = (
            upstream_status
            if upstream_status in (503, 504)
            else 502
        )

        raise HTTPException(
            status_code=status_code,
            detail="Downstream service failed"
        )

    except httpx.RequestError:

        logger.error(
            "upstream_unavailable",
            request_id=request_id,
            service="gateway"
        )

        raise HTTPException(
            status_code=503,
            detail="Downstream service unavailable"
        )

    except Exception as error:

        logger.error(
            "query_failed",
            request_id=request_id,
            service="gateway",
            error_type=type(error).__name__
        )

        raise HTTPException(
            status_code=502,
            detail="Query processing failed"
        )

    finally:

        REQUESTS.labels(
            status,
            settings.pipeline_mode
        ).inc()

        LATENCY.observe(
            perf_counter() - start
        )


UPLOADS = Counter(
    "rag_gateway_uploads_total",
    "Document upload requests",
    ["status"]
)


@app.post("/api/v1/documents")
async def upload_document(
    request: Request,
    response: Response,
    file: Annotated[UploadFile, File()],
    allow_review: Annotated[bool, Form()] = False
):
    """Forward a policy PDF to ingestion.

    There is no authentication: keep the gateway bound to localhost.
    """

    request_id = str(uuid4())
    response.headers["X-Request-ID"] = request_id
    status = "error"

    try:

        if settings.pipeline_mode != "real":
            raise HTTPException(
                status_code=503,
                detail="Document upload needs PIPELINE_MODE=real"
            )

        limit = settings.max_upload_mb * 1024 * 1024
        content = await file.read(limit + 1)

        if len(content) > limit:
            raise HTTPException(
                status_code=413,
                detail="PDF too large"
            )

        result = await ingest_document(
            request.app.state.http_client,
            file.filename or "",
            content,
            allow_review,
            request_id
        )

        status = result["status"]

        logger.info(
            "document_uploaded",
            service="gateway",
            request_id=request_id,
            document_id=result["document_id"],
            status=status
        )

        return {"request_id": request_id, **result}

    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail="Ingestion timed out"
        )

    except httpx.HTTPStatusError as error:

        upstream_status = error.response.status_code

        logger.error(
            "upload_rejected",
            service="gateway",
            request_id=request_id,
            upstream_status=upstream_status
        )

        # These describe what is wrong with the upload, so pass them on.
        if upstream_status in (400, 413, 422, 429, 503):
            raise HTTPException(
                status_code=upstream_status,
                detail=error.response.json().get(
                    "detail", "Upload rejected"
                )
            )

        raise HTTPException(
            status_code=502,
            detail="Ingestion failed"
        )

    except httpx.RequestError:
        raise HTTPException(
            status_code=503,
            detail="Ingestion service unavailable"
        )

    finally:
        UPLOADS.labels(status).inc()
