"""Version-bound table registry for the five-policy corpus."""
import json
from pathlib import Path

REGISTRY = Path('datasets/structured/tables.json')

def tables_for(filename, sha256):
    registry = json.loads(REGISTRY.read_text())
    return [t for t in registry['tables'] if t['filename']==filename and t['sha256']==sha256]

def table_chunks(tables, document_id, source_url):
    for table in tables:
        for i,row in enumerate(table['rows']):
            assert len(row)==len(table['headers'])
            text = '\n'.join([f"Source page(s): {table.get('source_pages', [table['page']])}",f"Policy: {table['filename']}",f"Benefit: {table['section']}", *[f'{h}: {v}' for h,v in zip(table['headers'],row)]])
            yield dict(text=text, document_id=document_id,document_name=table['filename'],page=table['page'],section=table['section'],source_url=source_url,content_type='table_row',table_id=table['table_id'],chunk_index=i, extraction_method=table['extraction_method'],manually_verified=table['manually_verified'],requires_review=not table['manually_verified'],source_pages=table.get('source_pages',[table['page']]))
