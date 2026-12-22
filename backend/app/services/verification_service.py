from sqlalchemy.orm import Session
import shlex
from .checks.dhcp_checks import DHCP_QUERY

from ..models.intent_verification_requirement import IntentVerificationRequirement
from .handler_registry import run_post_verification_handler
from .router_state_service import state_available, state_to_dict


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


def verify_post_deployment(requirement, post_state, rendered_parameters: dict, commands=()) -> dict:
    if not state_available(post_state):
        return {"status": "failed", "summary": "Post-deployment router state is unavailable or incomplete. Check the router before retrying."}
    if not requirement:
        return {"status": "not_configured", "summary": "No verification requirement is configured for this template."}
    result = run_post_verification_handler(
        requirement.verification_logic_type,
        state_to_dict(post_state),
        rendered_parameters,
        requirement.intent_type,
        commands,
        getattr(post_state, "ssh_endpoint", None),
    )
    if requirement.intent_type == "remove_dhcp_subnet" and result.get("passed") and commands:
        output = (post_state.raw_command_outputs or {}).get(DHCP_QUERY)
        path = shlex.split(commands[1])[1:]
        if len(path) in (2, 4):
            scope = "DHCP service" if len(path) == 2 else f"DHCP shared network {path[-1]}"
            try:
                absent = isinstance(output, str) and not any(
                    shlex.split(line)[:len(path) + 1] == ["set", *path] for line in output.splitlines()
                )
            except ValueError:
                absent = False
            result = {"passed": absent, "message": f"{scope} removal " + ("confirmed." if absent else "could not be confirmed."),
                      "details": {"checked_values": [scope], "expected_post_state": "absent"}}
    return {
        "status": "passed" if result.get("passed") else "failed",
        "summary": result.get("message"),
        "checked_state_sections": requirement.required_state_sections or [],
        "verification_logic_type": requirement.verification_logic_type,
        "verification_details": result.get("details") or {},
    }
