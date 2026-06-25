from pydantic import BaseModel, Field


class GenerateConfigurationRequest(BaseModel):
    router_id: str
    request_text: str
    refinement_messages: list[str] = Field(default_factory=list)
    conversation_context: list[dict] = Field(default_factory=list)
    configuration_domain: str | None = None
    ai_provider: str | None = None
    ai_model: str | None = None


class GenerateConfigurationResponse(BaseModel):
    generation_id: str
    router_id: str
    interpreted_intent: str
    configuration_domain: str | None = None
    intent_type: str | None = None
    selected_policy: str | None = None
    selected_template_code: str | None = None
    validation_result: str
    risk_base_level: str | None = None
    risk_summary: str
    generated_commands: list[str] = Field(default_factory=list)
    explanation: str
    configuration_explanation: str | None = None
    validation_explanation: str | None = None
    risk_explanation: str | None = None
    extracted_state_summary: str | None = None
    state_validation_result: dict = Field(default_factory=dict)
    requires_authorization: bool = True
    mfa_required: bool = False


class DeploymentAuthorizationRequest(BaseModel):
    generation_id: str
    password: str
    one_time_code: str | None = None


class DeploymentAuthorizationResponse(BaseModel):
    deployment_status: str
    verification_status: str | None = None
    checked_state_sections: list[str] = Field(default_factory=list)
    verification_summary: str | None = None
    final_explanation: str | None = None
