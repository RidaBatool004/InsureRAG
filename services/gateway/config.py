from typing import Literal

from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict
)


class GatewaySettings(BaseSettings):

    pipeline_mode: Literal[
        "mock",
        "real"
    ] = "mock"

    query_embedding_url: str = (
        "http://localhost:8005"
    )

    retrieval_url: str = (
        "http://localhost:8003"
    )

    generation_url: str = (
        "http://localhost:8004"
    )

    ingestion_url: str = (
        "http://localhost:8001"
    )

    upstream_timeout_seconds: float = 120

    # OCR of a scanned policy takes far longer than answering a question.
    ingestion_timeout_seconds: float = 600

    max_upload_mb: int = 50

    top_k: int = 5

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore"
    )


settings = GatewaySettings()