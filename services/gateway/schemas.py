from pydantic import BaseModel, Field


class QueryRequest(BaseModel):

    question: str = Field(
        min_length=1,
        max_length=2000
    )


class Citation(BaseModel):

    chunk_id: str

    document_id: str

    document_name: str

    page: int

    section: str | None = None

    source_url: str | None = None


class QueryResponse(BaseModel):

    request_id: str

    question: str

    answer: str

    abstained: bool

    citations: list[Citation]

    latency_ms: float

    retrieved_count: int

    simulated: bool = False

    pipeline_mode: str