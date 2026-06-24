from functools import lru_cache
import os
from pathlib import Path
from urllib.parse import urlparse

from dotenv import find_dotenv, load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings


def _load_backend_env() -> str:
    env_path = find_dotenv(usecwd=True)
    if not env_path:
        env_path = str(Path(__file__).resolve().parents[2] / ".env")
    load_dotenv(env_path, override=True, encoding="utf-8-sig")
    return env_path


ENV_PATH = _load_backend_env()


class Settings(BaseSettings):
    database_url: str = Field(
        default="postgresql+psycopg2://postgres:password@localhost:5432/router_automation_db",
        alias="DATABASE_URL",
    )
    jwt_secret_key: str = Field(default="change_this", alias="JWT_SECRET_KEY")
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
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


def print_safe_environment_debug() -> None:
    database_url = os.getenv("DATABASE_URL")
    parsed = urlparse(database_url or "")

    print("ENV file loaded:", ENV_PATH)
    print("DATABASE_URL exists:", bool(database_url))
    print("DB user:", parsed.username)
    print("DB host:", parsed.hostname)
    print("DB port:", parsed.port)
    print("DB name:", parsed.path.lstrip("/"))
    print("DB password present:", bool(parsed.password))
    print("DB password length:", len(parsed.password or ""))
