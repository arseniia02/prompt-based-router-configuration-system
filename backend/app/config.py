from functools import lru_cache
from pathlib import Path

from dotenv import find_dotenv, load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings


def _load_backend_env() -> None:
    env_path = find_dotenv(usecwd=True)
    if not env_path:
        env_path = str(Path(__file__).resolve().parents[2] / ".env")
    load_dotenv(env_path, override=True, encoding="utf-8-sig")


_load_backend_env()


class Settings(BaseSettings):
    database_url: str = Field(
        default="postgresql+psycopg2://postgres:password@localhost:5432/router_automation_db",
        alias="DATABASE_URL",
    )
    ai_provider: str = Field(default="openai", alias="AI_PROVIDER")
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    openai_model: str = Field(default="", alias="OPENAI_MODEL")
    local_ai_base_url: str = Field(default="http://localhost:11434", alias="LOCAL_AI_BASE_URL")
    local_ai_model: str = Field(default="gemma", alias="LOCAL_AI_MODEL")

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8-sig"
        extra = "allow"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
