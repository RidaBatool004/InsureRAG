import os,threading,time
from contextlib import asynccontextmanager
from typing import Literal
import numpy as np
import torch
from sentence_transformers import SentenceTransformer
from fastapi import FastAPI,HTTPException,Request,Response
from pydantic import BaseModel,Field
from prometheus_client import Counter,Histogram,generate_latest,CONTENT_TYPE_LATEST
import structlog
from dotenv import load_dotenv
load_dotenv()
MODEL=os.getenv('EMBEDDING_MODEL','BAAI/bge-small-en-v1.5')
PREFIX='Represent this sentence for searching relevant passages: '
log=structlog.get_logger(service='embedding')
structlog.configure(processors=[structlog.processors.TimeStamper(fmt='iso'),structlog.processors.JSONRenderer()])
lat=Histogram('rag_embedding_duration_seconds','Embedding duration',['input_type'])
count=Counter('rag_embedded_texts_total','Embedded texts',['input_type'])
errors=Counter('rag_embedding_errors_total','Embedding errors')
lock=threading.Lock()
@asynccontextmanager
async def lifespan(app):
    torch.set_num_threads(int(os.getenv('EMBEDDING_THREADS','2')))
    app.state.model=SentenceTransformer(MODEL,device='cpu')
    assert app.state.model.get_sentence_embedding_dimension()==384
    yield
app=FastAPI(lifespan=lifespan)
class EmbedRequest(BaseModel):
    texts:list[str]=Field(min_length=1,max_length=64)
    input_type:Literal['document','query']
@app.get('/health/live')
def live():return {'status':'alive'}
@app.get('/health/ready')
def ready():return {'status':'ready','model':MODEL}
@app.get('/metrics')
def metrics():return Response(generate_latest(),headers={'Content-Type':CONTENT_TYPE_LATEST})
@app.post('/embed')
def embed(body:EmbedRequest,request:Request):
    start=time.perf_counter(); m=request.app.state.model
    texts=[(PREFIX if body.input_type=='query' else '')+s for s in body.texts]
    try:
        if any(not s.strip() for s in body.texts):raise HTTPException(422,'Empty input')
        if any(len(m.tokenizer(s,add_special_tokens=True,truncation=False)['input_ids'])>min(512,m.max_seq_length) for s in texts):raise HTTPException(422,'Input exceeds token limit')
        with lock: vectors=m.encode(texts,batch_size=int(os.getenv('EMBEDDING_BATCH_SIZE','8')),normalize_embeddings=True,show_progress_bar=False)
        if not np.isfinite(vectors).all():raise ValueError('Nonfinite embedding')
        count.labels(body.input_type).inc(len(texts)); elapsed=time.perf_counter()-start
        log.info('embedding_completed',request_id=request.headers.get('X-Request-ID'),duration_ms=elapsed*1000)
        return {'embeddings':vectors.tolist(),'model':MODEL,'dimensions':384,'latency_ms':elapsed*1000}
    except HTTPException:raise
    except Exception as e:
        errors.inc();log.error('embedding_failed',error_type=type(e).__name__);raise HTTPException(503,'Embedding failed')
    finally:lat.labels(body.input_type).observe(time.perf_counter()-start)
