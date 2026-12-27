from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    github_token: SecretStr | None =None
    mcp_port: int = Field(default=8003, gt = 0, le=65535)
    mcp_host: str = "127.0.0.1"
    github_timeout_seconds: float = Field(default=20.0, gt = 0)
    max_diff_chars:int = Field(default=60_000, gt=0)
    max_context_files:int = Field(default=3, ge=0)
    max_file_chars:int = Field(default=20_000, gt=0)
    llm_provider: Literal["openai", "groq", "gemini"] = "openai"
    llm_model: str = ""
    llm_timeout_seconds: float = Field(default=45.0, gt=0)
    openai_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None
    mcp_server_url: str = "http://127.0.0.1:8003/mcp"

    code_review_host: str = "127.0.0.1"
    code_review_port: int = Field(default=8001, gt=0, lt=65535)
    code_review_public_url: str = "http://127.0.0.1:8001"

    security_host: str = "127.0.0.1"
    security_port: int = Field(default=8002, gt=0, lt=65535)
    security_public_url: str = "http://127.0.0.1:8002"

    guidelines_host: str = "127.0.0.1"
    guidelines_port: int = Field(default=8004, gt=0, lt=65535)
    guidelines_public_url: str = "http://127.0.0.1:8004"


    orchestrator_host: str = "127.0.0.1"
    orchestrator_port: int = Field(default=8000, gt=0, le=65535)
    specialist_agent_urls: str = "http://127.0.0.1:8001,http://127.0.0.1:8002,http://127.0.0.1:8004"
    agent_timeout_seconds: float = Field(default=60.0, gt=0)
    
    
    @field_validator("github_token", "openai_api_key", "gemini_api_key","groq_api_key",mode="before")
    @classmethod
    def empty_token_to_none(cls, v):
        if isinstance(v, str) and not v.strip():
            return None
        return v

    def parsed_specialist_urls(self) -> list[str]:
        return [
            url.strip().rstrip("/")
            for url in self.specialist_agent_urls.split(",")
            if url.strip()
    ]
    


@lru_cache
def get_settings() -> Settings:
    return Settings()

