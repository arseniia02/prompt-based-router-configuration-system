import os
from pathlib import Path

from dotenv import set_key


ENV_PATH = Path(__file__).resolve().parents[2] / ".env"


def resolve_router_secret(credential_reference: str | None) -> str | None:
    if not credential_reference:
        return None
    return os.getenv(credential_reference)


def save_router_secret_to_env(credential_reference: str | None, secret_value: str | None) -> None:
    if not credential_reference or not secret_value:
        return
    ENV_PATH.parent.mkdir(parents=True, exist_ok=True)
    ENV_PATH.touch(exist_ok=True)
    set_key(str(ENV_PATH), credential_reference, secret_value)
    os.environ[credential_reference] = secret_value
