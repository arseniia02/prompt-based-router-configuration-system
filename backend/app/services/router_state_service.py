from sqlalchemy.orm import Session

from ..models.router_network_state import RouterNetworkState
from ..models.router_state_collection_command import RouterStateCollectionCommand
from ..utils.secrets import resolve_router_secret
from ..utils.ssh_client import run_show_commands
from .ai_service import extract_router_state_with_ai


def command_texts_for_codes(db: Session, command_codes: list[str]) -> list[str]:
    if not command_codes:
        return []
    rows = (
        db.query(RouterStateCollectionCommand)
        .filter(RouterStateCollectionCommand.command_code.in_(command_codes))
        .all()
    )
    return [row.command_text for row in rows]


def command_details_for_codes(db: Session, command_codes: list[str]) -> list[dict]:
    if not command_codes:
        return []
    rows = (
        db.query(RouterStateCollectionCommand)
        .filter(RouterStateCollectionCommand.command_code.in_(command_codes))
        .all()
    )
    return [
        {
            "command_code": row.command_code,
            "command_text": row.command_text,
            "description": row.command_purpose,
            "output_section": row.output_section,
            "configuration_domain": row.configuration_domain,
        }
        for row in rows
    ]


def user_visible_command_texts_for_codes(db: Session, command_codes: list[str]) -> list[str]:
    return [command for command in command_texts_for_codes(db, command_codes) if is_user_visible_state_command(command)]


def user_visible_command_details_for_codes(db: Session, command_codes: list[str]) -> list[dict]:
    return [
        detail
        for detail in command_details_for_codes(db, command_codes)
        if is_user_visible_state_command(detail.get("command_text"))
    ]


def user_visible_command_outputs(outputs: dict | None) -> dict:
    return {
        command: output
        for command, output in (outputs or {}).items()
        if is_user_visible_state_command(command)
    }


def is_user_visible_state_command(command: str | None) -> bool:
    normalized = (command or "").strip().lower()
    if not normalized or normalized == "__full_session__":
        return False
    if "show configuration commands" in normalized:
        return False
    if "show configuration json" in normalized:
        return False
    return True


def collect_and_store_state(
    db: Session,
    *,
    router,
    collection_phase: str,
    command_codes: list[str],
    ai_provider: str | None = None,
    ai_model: str | None = None,
    related_intent_type: str | None = None,
    related_policy_code: str | None = None,
    related_template_code: str | None = None,
) -> RouterNetworkState:
    commands = command_texts_for_codes(db, command_codes)
    if not commands:
        commands = ["show configuration commands", "show interfaces", "show ip route"]
    secret = resolve_router_secret(router.credential_reference)
    if not secret:
        state = RouterNetworkState(
            router_id=router.router_id,
            collection_phase=collection_phase,
            related_intent_type=related_intent_type,
            related_policy_code=related_policy_code,
            related_template_code=related_template_code,
            collection_status="failed",
            router_reachable=False,
            router_status=f"Credential reference {router.credential_reference} is not configured in backend .env.",
            raw_command_outputs={},
            interfaces_data={},
            routing_data={},
            vlans_data={},
            access_control_data={},
            nat_data={},
            services_data={},
            management_access_data={},
            system_info={},
            parsed_network_objects={},
            state_summary=None,
            ai_extraction_status="not_available",
            ai_extraction_notes="Router state collection did not start because the SSH secret was missing.",
        )
        db.add(state)
        db.commit()
        db.refresh(state)
        return state
    ssh_result = run_show_commands(str(router.management_ip), router.ssh_port, router.ssh_username, secret, commands)
    extracted = extract_router_state_with_ai(ssh_result.outputs, ai_provider, ai_model) if ssh_result.ok else {}
    if extracted.get("error"):
        extracted = {}
    state = RouterNetworkState(
        router_id=router.router_id,
        collection_phase=collection_phase,
        related_intent_type=related_intent_type,
        related_policy_code=related_policy_code,
        related_template_code=related_template_code,
        collection_status="successful" if ssh_result.ok else "failed",
        router_reachable=ssh_result.ok,
        router_status=ssh_result.message,
        raw_command_outputs=ssh_result.outputs,
        interfaces_data=extracted.get("interfaces_data", {}),
        routing_data=extracted.get("routing_data", {}),
        vlans_data=extracted.get("vlans_data", {}),
        access_control_data=extracted.get("access_control_data", {}),
        nat_data=extracted.get("nat_data", {}),
        services_data=extracted.get("services_data", {}),
        management_access_data=extracted.get("management_access_data", {}),
        system_info=extracted.get("system_info", {}),
        parsed_network_objects=extracted.get("parsed_network_objects", {}),
        state_summary=extracted.get("state_summary"),
        ai_extraction_status="completed" if extracted else "not_available",
        ai_extraction_notes=extracted.get("ai_extraction_notes"),
    )
    db.add(state)
    db.commit()
    db.refresh(state)
    return state


def state_to_dict(state: RouterNetworkState) -> dict:
    return {
        "raw_command_outputs": state.raw_command_outputs or {},
        "interfaces_data": state.interfaces_data or {},
        "routing_data": state.routing_data or {},
        "vlans_data": state.vlans_data or {},
        "access_control_data": state.access_control_data or {},
        "nat_data": state.nat_data or {},
        "services_data": state.services_data or {},
        "management_access_data": state.management_access_data or {},
        "system_info": state.system_info or {},
    }
