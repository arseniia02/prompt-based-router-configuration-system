from enum import Enum

from pydantic import BaseModel, Field


class RequestType(str, Enum):
    APPLICATION_HELP = "application_help"
    NETWORK_QUESTION = "network_question"
    EXAMPLE_REQUEST = "example_request"
    CONFIGURATION_REQUEST = "configuration_request"
    CURRENT_STATE = "current_state"
    CLARIFICATION = "clarification"
    OUT_OF_SCOPE = "out_of_scope"


class ClassifiedMessage(BaseModel):
    request_type: RequestType
    answer: str | None = None
    configuration_domain: str | None = None
    intent_type: str | None = None
    parameters: dict = Field(default_factory=dict)
    summary: str | None = None
    examples: list[dict[str, str]] = Field(default_factory=list)


class GenerateConfigurationRequest(BaseModel):
    router_id: str | None = None
    request_text: str
    refinement_messages: list[str] = Field(default_factory=list)
    conversation_context: list[dict] = Field(default_factory=list)
    configuration_domain: str | None = None
    ai_provider: str | None = None
    ai_model: str | None = None


class DeploymentAuthorizationRequest(BaseModel):
    generation_id: str
    password: str
