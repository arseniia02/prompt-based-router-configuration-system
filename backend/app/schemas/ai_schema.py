from pydantic import BaseModel


class AIProviderOut(BaseModel):
    providers: list[dict[str, str]]

