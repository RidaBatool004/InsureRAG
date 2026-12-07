# InsureRAG
Production-oriented Insurance Policy RAG System with Kubernetes and RAGOps

Upload insurance policy PDFs, ask questions, and get answers with document and
page citations.

```bash
PIPELINE_MODE=real docker compose -f docker-compose.data.yml -f docker-compose.application.yml up -d --build
```

Then open <http://localhost:8000>. The index must be filled once first.

- [Running and testing](docs/deployment.md)
- [Architecture](docs/architecture.md)
- [API contracts](docs/api-contracts.md)
- [Dataset](docs/dataset.md)
- [Monitoring](docs/monitoring.md)
- [Load testing](docs/load-testing.md)
