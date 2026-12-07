import os
import time
import uuid
from contextlib import asynccontextmanager

import structlog
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Response
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from qdrant_client import QdrantClient

from .schemas import Query
from .engine import retrieve_contexts, RetrievalInputError

load_dotenv()
COLLECTION = os.getenv('QDRANT_COLLECTION', 'insurance_policies_v1')
structlog.configure(processors=[structlog.processors.TimeStamper(fmt='iso'),
                               structlog.processors.add_log_level,
                               structlog.processors.JSONRenderer()])
log = structlog.get_logger(service='retrieval')
lat = Histogram('rag_retrieval_duration_seconds', 'Retrieval duration')
errors = Counter('rag_retrieval_errors_total', 'Retrieval errors')
requests = Counter('rag_retrieval_requests_total', 'Retrieval requests', ['status'])
stages = Histogram('rag_retrieval_stage_duration_seconds', 'Retrieval stage duration', ['stage'])
context_count = Histogram('rag_retrieval_context_count', 'Returned contexts', buckets=(0, 1, 3, 5, 8, 15, 30))


@asynccontextmanager
async def lifespan(app):
    app.state.db = QdrantClient(url=os.getenv('QDRANT_URL', 'http://localhost:6333'),
                               api_key=os.getenv('QDRANT_API_KEY') or None, timeout=15)
    try:
        yield
    finally:
        app.state.db.close()


app = FastAPI(lifespan=lifespan)


@app.get('/health/live')
def live():
    return {'status': 'alive'}


@app.get('/health/ready')
def ready(request: Request):
    try:
        request.app.state.db.get_collection(COLLECTION)
    except Exception as exc:
        raise HTTPException(503, 'Qdrant unavailable') from exc
    return {'status': 'ready'}


@app.get('/metrics')
def metrics():
    return Response(generate_latest(), headers={'Content-Type': CONTENT_TYPE_LATEST})


@app.post('/retrieve')
def retrieve(body: Query, request: Request):
    start = time.perf_counter()
    rid = request.headers.get('X-Request-ID') or str(uuid.uuid4())
    status = 'error'
    try:
        result = retrieve_contexts(request.app.state.db, COLLECTION, body)
        for stage, duration_ms in result['stage_latency_ms'].items():
            stages.labels(stage).observe(duration_ms / 1000)
        result['latency_ms'] = (time.perf_counter() - start) * 1000
        result['request_id'] = rid
        context_count.observe(len(result['chunks']))
        status = 'success'
        log.info('retrieval_completed', request_id=rid, duration_ms=result['latency_ms'],
                 retrieval_mode=result['retrieval_mode'], routed_documents=result['routed_documents'],
                 candidate_count=result['candidate_count'],
                 retrieved_chunk_ids=[c['chunk_id'] for c in result['chunks']])
        return result
    except RetrievalInputError as exc:
        status = 'invalid'
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        errors.inc()
        log.error('retrieval_failed', request_id=rid, error_type=type(exc).__name__)
        raise HTTPException(503, 'Retrieval unavailable') from exc
    finally:
        requests.labels(status).inc()
        lat.observe(time.perf_counter() - start)
