from pydantic import BaseModel, ConfigDict, Field


class QueryRequest(BaseModel):

    # Stripped first, so a question of only spaces is rejected here.
    model_config = ConfigDict(str_strip_whitespace=True)

    question: str = Field(
        min_length=1,
        max_length=2000
    )

    # For evaluation and debugging: also return what the model was given.
    include_contexts: bool = False


class Citation(BaseModel):

    chunk_id: str

    document_id: str

    document_name: str

    page: int

    section: str | None = None

    source_url: str | None = None


class RetrievedContext(BaseModel):

    chunk_id: str
    document_id: str
    document_name: str
    page: int
    text: str


class Usage(BaseModel):

    input_tokens: int
    output_tokens: int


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

    # Present only when include_contexts was requested.
    contexts: list[RetrievedContext] | None = None

    usage: Usage | None = None
