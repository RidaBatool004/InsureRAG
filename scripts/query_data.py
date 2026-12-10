import argparse
import os
import httpx
from dotenv import load_dotenv


def main():
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument('question')
    parser.add_argument('--dense', action='store_true')
    parser.add_argument('--no-neighbors', action='store_true')
    parser.add_argument('--top-k', type=int, default=5)
    args = parser.parse_args()
    with httpx.Client(timeout=120) as client:
        response = client.post(os.getenv('QUERY_EMBEDDING_URL', 'http://localhost:8002') + '/embed',
                               json={'texts': [args.question], 'input_type': 'query'})
        response.raise_for_status()
        body = {'vector': response.json()['embeddings'][0], 'top_k': args.top_k}
        if not args.dense:
            body.update(question=args.question, candidate_k=max(20, args.top_k),
                        expand_neighbors=not args.no_neighbors)
        response = client.post(os.getenv('RETRIEVAL_URL', 'http://localhost:8003') + '/retrieve', json=body)
        response.raise_for_status()
        result = response.json()
    print('Mode:', result.get('retrieval_mode'), 'Policies:', result.get('routed_documents'))
    for i, chunk in enumerate(result['chunks'], 1):
        print(f"\nContext {i}: {chunk['document_name']} p.{chunk['page']} | {chunk.get('retrieval_reason')} | dense={chunk['score']} | rerank={chunk.get('rerank_score')}\n{chunk['text']}")
    print('\nStage latency (ms):', result.get('stage_latency_ms'))
    print('Retrieval latency (ms):', result['latency_ms'])


if __name__ == '__main__':
    main()
