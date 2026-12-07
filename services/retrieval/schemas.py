import math
from pydantic import BaseModel, Field, field_validator, model_validator


class Query(BaseModel):
    vector: list[float] = Field(min_length=384, max_length=384)
    top_k: int = Field(default=5, ge=1, le=20)
    question: str | None = Field(default=None, max_length=4000)
    candidate_k: int = Field(default=20, ge=1, le=100)
    expand_neighbors: bool = True
    max_contexts: int | None = Field(default=None, ge=1, le=30)

    @field_validator('vector')
    @classmethod
    def valid_vector(cls, value):
        if not all(map(math.isfinite, value)) or not any(value):
            raise ValueError('Invalid vector')
        return value

    @field_validator('question')
    @classmethod
    def normalize_question(cls, value):
        return value.strip() or None if value is not None else None

    @model_validator(mode='after')
    def valid_budget(self):
        if self.question and self.candidate_k < self.top_k:
            raise ValueError('candidate_k must be at least top_k')
        if self.max_contexts is not None and self.max_contexts < self.top_k:
            raise ValueError('max_contexts must be at least top_k')
        return self
