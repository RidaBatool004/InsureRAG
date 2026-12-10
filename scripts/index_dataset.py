import json,hashlib,os
from pathlib import Path
import httpx
manifest=json.loads(Path('datasets/manifest.json').read_text())
assert manifest['total_documents']==5 and manifest['total_pages']==62
with httpx.Client(timeout=900) as c:
    for d in manifest['documents']:
        p=Path('datasets/raw')/d['filename']; assert hashlib.sha256(p.read_bytes()).hexdigest()==d['sha256'], f'Hash mismatch: {p}'
        with p.open('rb') as f:
            r=c.post(os.getenv('INGESTION_URL','http://localhost:8001')+'/ingest',files={'file':(p.name,f,'application/pdf')},data={'document_id':d['document_id'],'source_url':d.get('source_page',''),'allow_review':'true'})
        print(p.name,r.status_code,r.text,flush=True);r.raise_for_status()
