from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    service_api_key: str | None = None
    companies_house_api_key: str | None = None
    enable_web_search: bool = True
    web_search_max_results: int = Field(default=8, ge=1, le=20)
    web_fetch_timeout_seconds: int = Field(default=12, ge=3, le=60)
    azure_openai_endpoint: str | None = None
    azure_openai_api_key: str | None = None
    azure_openai_api_version: str = "2024-06-01"
    azure_openai_deployment: str | None = None
    kruncher_api_key: str | None = None
    kruncher_base_url: str = "https://api.kruncher.ai"
    tavily_api_key: str | None = None
    allow_insecure_tls: bool = False
    output_dir: Path = Path("output")

    @field_validator("*", mode="before")
    @classmethod
    def strip_wrapping_quotes(cls, value):
        if isinstance(value, str) and len(value) >= 2 and value[0] == value[-1] == '"':
            return value[1:-1]
        return value


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    return settings
