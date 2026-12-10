import os,json,hashlib,uuid,time,threading,tempfile,re
from pathlib import Path
from contextlib import asynccontextmanager
import httpx,pymupdf
from dotenv import load_dotenv
from transformers import AutoTokenizer
from qdrant_client import QdrantClient,models
from fastapi import FastAPI,HTTPException,Request,UploadFile,File,Form,Response
from prometheus_client import Counter,Histogram,generate_latest,CONTENT_TYPE_LATEST
import structlog
from .ocr import extract_ocr
from .table_extractor import tables_for,table_chunks
load_dotenv()
MODEL=os.getenv('EMBEDDING_MODEL','BAAI/bge-small-en-v1.5'); COLLECTION=os.getenv('QDRANT_COLLECTION','insurance_policies_v1')
SIZE=int(os.getenv('CHUNK_SIZE','256')); OVERLAP=int(os.getenv('CHUNK_OVERLAP','26'))
assert 0<=OVERLAP<SIZE<=480
URL=os.getenv('DOCUMENT_EMBEDDING_URL','http://localhost:8002')
REG=Path('datasets/structured/tables.json'); MANIFEST=Path('datasets/manifest.json'); CACHE=Path('datasets/processed/hybrid_extraction')
VERSION=hashlib.sha256(f'parser-v3|{MODEL}|{SIZE}|{OVERLAP}|'.encode()+REG.read_bytes()).hexdigest()
lock=threading.Lock(); log=structlog.get_logger(service='ingestion')
structlog.configure(processors=[structlog.processors.TimeStamper(fmt='iso'),structlog.processors.JSONRenderer()])
counts=Counter('rag_ingestion_documents_total','Ingestion outcomes',['status']); chunks_count=Counter('rag_ingestion_chunks_total','Indexed chunks'); duration=Histogram('rag_ingestion_duration_seconds','Ingestion duration',buckets=(1,5,10,30,60,120,300,600)); ocr_count=Counter('rag_ocr_pages_total','OCR pages used'); failures=Counter('rag_extraction_failures_total','Extraction failures')
@asynccontextmanager
async def lifespan(app):
    app.state.tokenizer=AutoTokenizer.from_pretrained(MODEL,use_fast=True)
    c=QdrantClient(url=os.getenv('QDRANT_URL','http://localhost:6333'),api_key=os.getenv('QDRANT_API_KEY') or None,timeout=30)
    if not c.collection_exists(COLLECTION):c.create_collection(COLLECTION,vectors_config=models.VectorParams(size=384,distance=models.Distance.COSINE),shard_number=int(os.getenv('QDRANT_SHARD_NUMBER','1')),replication_factor=int(os.getenv('QDRANT_REPLICATION_FACTOR','1')))
    app.state.db=c;yield;c.close()
app=FastAPI(lifespan=lifespan)
@app.get('/health/live')
def live():return {'status':'alive'}
@app.get('/health/ready')
def ready(request:Request):
    try:request.app.state.db.get_collection(COLLECTION)
    except Exception:raise HTTPException(503,'Qdrant unavailable')
    return {'status':'ready'}
@app.get('/metrics')
def metrics():return Response(generate_latest(),headers={'Content-Type':CONTENT_TYPE_LATEST})
def split(text,tok):
    text=text.replace('\x00','').replace('\ue006','•').strip(); offsets=tok(text,add_special_tokens=False,return_offsets_mapping=True,truncation=False)['offset_mapping']; start=0
    while start<len(offsets):
        end=min(start+SIZE,len(offsets)); value=text[offsets[start][0]:offsets[end-1][1]].strip()
        if value:yield value
        if end==len(offsets):break
        start=end-OVERLAP

def native_without_tables(page,tables):
    # Remove only known table regions; retain surrounding policy conditions.
    regions=[pymupdf.Rect(t['bbox']) for t in tables if t.get('bbox')]
    if any(t['extraction_method']=='layout_blocks' for t in tables):
        # For the known borderless injury schedules, remove only bullet blocks
        # belonging to the schedule and retain the numbered policy conditions.
        n=page.number+1
        bounds={7:(680,10000),8:(0,10000),9:(0,10000),10:(0,190),14:(100,10000),15:(0,10000),16:(0,260)}[n]
        return '\n'.join(b[4] for b in page.get_text('blocks',sort=True) if not (bounds[0]<=b[1]<=bounds[1] and (b[4].strip().startswith('\ue006') or 'Injury Table' in b[4])))
    if not regions:return page.get_text('text',sort=True)
    lines=[]
    for b in page.get_text('dict',sort=True)['blocks']:
        for line in b.get('lines',[]):
            rect=pymupdf.Rect(line['bbox']); center=pymupdf.Point((rect.x0+rect.x1)/2,(rect.y0+rect.y1)/2)
            if not any(center in r for r in regions):lines.append(''.join(s['text'] for s in line['spans']))
    return '\n'.join(lines)

def manifest_entry(digest):
    return next((d for d in json.loads(MANIFEST.read_text())['documents'] if d['sha256']==digest),None)

def build_pages(path,filename,digest,allow_review):
    tables=tables_for(filename,digest); manifest=json.loads(MANIFEST.read_text()); entry=next((d for d in manifest['documents'] if d['filename']==filename and d['sha256']==digest),None)
    cache_dir=CACHE/Path(filename).stem; report=cache_dir/'report.json'
    # Existing experimental cache is trusted ONLY by explicit opt-in, because
    # the old report did not store a hash of its source PDF.
    cached={}
    if entry and os.getenv('USE_EXISTING_EXTRACTION','false').lower()=='true' and report.exists():
        data=json.loads(report.read_text()); cached={r['page']:r for r in data['pages'] if r['status']=='extracted'}
    pages=[]
    with pymupdf.open(path) as pdf:
        if pdf.needs_pass or not 0<len(pdf)<=100:raise HTTPException(400,'Unsupported PDF')
        for n,page in enumerate(pdf,1):
            ts=[t for t in tables if t['page']==n]; native=page.get_text('text',sort=True).strip(); method='native'; review=False
            if len(native)>=50:text=native_without_tables(page,ts)
            else:
                review=True; ocr_count.inc(); cache_file=cache_dir/f'page_{n:03d}.txt'
                if n in cached and cache_file.exists():text=cache_file.read_text();method=cached[n]['extraction_method']
                else:
                    try:r=extract_ocr(page);text=r['text'];method=r['method']
                    except Exception as e:failures.inc();raise HTTPException(422,{'failed_page':n,'message':'OCR failed'}) from e
                # Preserve the full scanned page, including possible table text.
                # Reviewed table rows are additional evidence, not a claim that
                # the OCR transcript is correct.
            if not text.strip() and not ts:failures.inc();raise HTTPException(422,{'failed_page':n})
            pages.append((n,text,method,review))
    review_pages=sorted({n for n,_,_,r in pages if r}|{t['page'] for t in tables if not t['manually_verified']})
    if review_pages and not allow_review:raise HTTPException(422,{'message':'Review required; development override available','review_pages':review_pages})
    return pages,tables,review_pages
@app.post('/ingest')
def ingest(request:Request,file:UploadFile=File(...),document_id:str|None=Form(None),source_url:str|None=Form(None),allow_review:bool=Form(False)):
    start=time.perf_counter();status='error'; acquired=lock.acquire(False)
    if not acquired:raise HTTPException(429,'Ingestion busy')
    rid=request.headers.get('X-Request-ID') or str(uuid.uuid4())
    try:
        filename=Path(file.filename or '').name
        if not filename.lower().endswith('.pdf'):raise HTTPException(400,'Expected PDF')
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'input.pdf'; total=0; sha=hashlib.sha256()
            with path.open('wb') as f:
                while block:=file.file.read(1024*1024):
                    total+=len(block)
                    if total>50*1024*1024:raise HTTPException(413,'PDF too large')
                    sha.update(block);f.write(block)
            with path.open('rb') as f:
                if b'%PDF-' not in f.read(1024):raise HTTPException(400,'Invalid PDF')
            digest=sha.hexdigest(); known=manifest_entry(digest)
            # A corpus PDF keeps its manifest identity whatever it is called on
            # upload, so table binding and document routing still apply.
            if known:filename=known['filename']
            docid=document_id or (known['document_id'] if known else digest); db=request.app.state.db; tok=request.app.state.tokenizer
            # Version-specific deterministic IDs. Use separate collections for experiments.
            pages,tables,review=build_pages(path,filename,digest,allow_review)
            items=[]
            for n,text,method,flag in pages:
                for i,value in enumerate(split(text,tok)):
                    items.append(dict(text=value,document_id=docid,document_name=filename,page=n,section='Policy wording',source_url=source_url,chunk_index=i,content_type='text',extraction_method=method,requires_review=flag,manually_verified=False))
            items.extend(table_chunks(tables,docid,source_url))
            if not items:raise HTTPException(422,'No chunks')
            for x in items:
                key=f"{digest}:{VERSION}:{x['page']}:{x['content_type']}:{x.get('table_id','')}:{x['chunk_index']}"
                x.update(chunk_id=str(uuid.uuid5(uuid.NAMESPACE_URL,key)),document_hash=digest,index_version=VERSION)
            ids=[x['chunk_id'] for x in items]
            existing=db.retrieve(COLLECTION,ids=ids,with_payload=False,with_vectors=False)
            if len(existing)==len(ids):status='duplicate'; indexed=0
            else:
                points=[]
                with httpx.Client(timeout=120) as client:
                    for j in range(0,len(items),8):
                        batch=items[j:j+8]; response=client.post(URL+'/embed',json={'texts':[x['text'] for x in batch],'input_type':'document'},headers={'X-Request-ID':rid});response.raise_for_status();r=response.json()
                        if r['model']!=MODEL or r['dimensions']!=384 or len(r['embeddings'])!=len(batch):raise ValueError('Embedding contract mismatch')
                        points.extend(models.PointStruct(id=x['chunk_id'],vector=v,payload=x) for x,v in zip(batch,r['embeddings']))
                # One upsert for this small corpus document; not a distributed transaction.
                db.upsert(COLLECTION,points=points,wait=True)
                if len(db.retrieve(COLLECTION,ids=ids,with_payload=False,with_vectors=False))!=len(ids):raise ValueError('Incomplete index')
                status='indexed';indexed=len(items);chunks_count.inc(indexed)
            elapsed=(time.perf_counter()-start)*1000;log.info('document_processed',request_id=rid,document_id=docid,status=status,duration_ms=elapsed)
            return dict(document_id=docid,filename=filename,status=status,pages=len(pages),chunks_indexed=indexed,latency_ms=elapsed,pages_requiring_review=review)
    except HTTPException:raise
    except pymupdf.FileDataError:raise HTTPException(400,'Invalid PDF')
    except Exception as e:log.error('ingestion_failed',request_id=rid,error_type=type(e).__name__);raise HTTPException(503,'Ingestion failed')
    finally:lock.release();file.file.close();counts.labels(status).inc();duration.observe(time.perf_counter()-start)
