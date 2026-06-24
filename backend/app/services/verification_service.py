from sqlalchemy.orm import Session

from ..models.intent_verification_requirement import IntentVerificationRequirement
from .handler_registry import run_post_verification_handler
from .router_state_service import state_to_dict


def find_verification_requirement(db: Session, template_code: str, intent_type: str):
    return (
        db.query(IntentVerificationRequirement)
        .filter(
            IntentVerificationRequirement.template_code == template_code,
            IntentVerificationRequirement.intent_type == intent_type,
            IntentVerificationRequirement.is_active.is_(True),
        )
        .first()
    )


def verify_post_deployment(requirement, post_state, rendered_parameters: dict) -> dict:
    if not requirement:
        return {"status": "not_configured", "summary": "No verification requirement is configured for this template."}
    result = run_post_verification_handler(
        requirement.verification_logic_type,
        state_to_dict(post_state),
        rendered_parameters,
        requirement.intent_type,
    )
    return {
        "status": "passed" if result.get("passed") else "failed",
        "summary": result.get("message"),
        "checked_state_sections": requirement.required_state_sections or [],
        "verification_logic_type": requirement.verification_logic_type,
        "verification_details": result.get("details") or {},
    }
