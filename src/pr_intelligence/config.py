from functools import lru_cache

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

    
    
    @field_validator("github_token", mode="before")
    @classmethod
    def empty_token_to_none(cls, v):
        if isinstance(v, str) and not v.strip():
            return None
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()

