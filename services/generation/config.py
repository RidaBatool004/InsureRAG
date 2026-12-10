from typing import Literal

from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict
)


class GenerationSettings(BaseSettings):

    groq_api_key: str = ""

    groq_model: str = "openai/gpt-oss-20b"

    llm_mode: Literal["real", "mock"] = "real"

    llm_timeout_seconds: float = 30

    llm_max_retries: int = 2

    llm_max_output_tokens: int = 2048

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore"
    )


settings = GenerationSettings()