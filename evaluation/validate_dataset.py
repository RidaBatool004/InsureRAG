import json
from pathlib import Path
from collections import Counter
import argparse

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'datasets/evaluation'
EXPECTED = {'simple_factual':15,'complex_conditional':10,'cross_document':10,'exclusions':5,'unanswerable':5,'irrelevant':5}
MEMBERS = {'a':[8,5,5,2,3,2],'b':[7,5,5,3,2,3]}

def read(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]

def require(condition, message):
    if not condition:
        raise ValueError(message)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--require-reviewed', action='store_true')
    args=parser.parse_args()
    docs={d['document_id']:d['page_count'] for d in json.loads((ROOT/'datasets/manifest.json').read_text())['documents']}
    records=[]
    for m, distribution in MEMBERS.items():
        rows=read(BASE/f'member_{m}.jsonl')
        require(len(rows)==25, f'Member {m}: expected 25 rows')
        require(Counter(r['category'] for r in rows)==dict(zip(EXPECTED,distribution)),f'Member {m}: wrong distribution')
        for r in rows:
            ident=r['question_id']
            require(ident.startswith(m.upper()), f'{ident}: wrong member')
            require(bool(r['question'].strip()) and bool(r['reference_answer'].strip()),f'{ident}: empty text')
            answerable=r['category'] not in {'unanswerable','irrelevant'}
            require(r['answerable'] is answerable,f'{ident}: wrong answerability')
            refs=r['source_references']
            require(bool(refs)==answerable,f'{ident}: invalid references')
            for ref in refs:
                require(ref['document_id'] in docs and type(ref['page']) is int and 1<=ref['page']<=docs[ref['document_id']],f'{ident}: invalid page')
            if answerable:
                require(all(bool(ref.get('evidence', '').strip()) for ref in refs), f'{ident}: missing evidence')
            if r['category']=='cross_document':
                require(len({ref['document_id'] for ref in refs})>=2,f'{ident}: needs two policies')
            if args.require_reviewed:
                require(r.get('manually_verified') is True and bool(r.get('reviewed_by','').strip()),f'{ident}: missing human sign-off')
        records.extend(rows)
    require(len({r['question_id'] for r in records})==50,'Duplicate IDs')
    require(len({' '.join(r['question'].lower().split()) for r in records})==50,'Duplicate questions')
    require(Counter(r['category'] for r in records)==EXPECTED,'Wrong total distribution')
    (BASE/'evaluation_dataset.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in records),encoding='utf-8')
    print('PASS: 50 questions, distribution, unique IDs, reference ranges and answerability')
    print('Human sign-off required and checked' if args.require_reviewed else 'Human sign-off not checked (use --require-reviewed after review)')
    print('Saved datasets/evaluation/evaluation_dataset.jsonl')
if __name__=='__main__': main()
