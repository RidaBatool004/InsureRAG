from pydantic import BaseModel, Field


class RetrievedChunk(BaseModel):

    chunk_id: str

    document_id: str

    document_name: str

    page: int = Field(ge=1)

    section: str | None = None

    text: str = Field(
        min_length=1,
        max_length=20000
    )

    score: float | None = None

    source_url: str | None = None


class GenerationRequest(BaseModel):

    question: str = Field(
        min_length=1,
        max_length=2000
    )

    contexts: list[RetrievedChunk] = Field(
        default_factory=list,
        max_length=20
    )


class LLMAnswer(BaseModel):

    answer: str

    cited_chunk_ids: list[str]

    abstained: bool


class GenerationResponse(LLMAnswer):

    input_tokens: int = 0

    output_tokens: int = 0

    latency_ms: float

    simulated: bool = False