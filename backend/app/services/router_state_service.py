import re
from sqlalchemy.orm import Session

from ..models.router_network_state import RouterNetworkState
from ..models.router_state_collection_command import RouterStateCollectionCommand
from ..utils.secrets import resolve_router_secret
from ..utils.ssh_client import run_show_commands
from .ai_service import extract_router_state_with_ai
from .checks.dhcp_checks import DHCP_DELETIONS, DHCP_QUERY
from .checks.dns_checks import DNS_INTENTS, DNS_QUERY
from .checks.route_checks import ROUTE_INTENTS, ROUTE_QUERY, WAN_INTENTS
from .checks.interface_checks import ETHERNET_QUERY, LAN_ADDITIONS, LAN_REMOVALS, WAN_DHCP_INTENTS
from .checks.ssh_checks import SSH_CHANGES, SSH_QUERY, FIREWALL_QUERY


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


VERIFICATION_FILTERS = {
    DNS_QUERY: r"set system name-server ['\w.:%-]+",
    DHCP_QUERY: r"set service dhcp-server(?: [^\r\n]+)?",
    'show configuration commands | match "firewall ipv4"': r"set firewall ipv4 .+",
    'show configuration commands | match "nat source"': r"set nat source .+",
    'show configuration commands | match "service ssh"': r"set service ssh(?: (?:port|listen-address|disable-password-authentication|disable-host-validation|disable)(?: ['\w.:%-]+)?)?",
}


def verification_outputs(outputs: dict | None) -> dict:
    visible = user_visible_command_outputs(outputs)
    for command, output in (outputs or {}).items():
        pattern = VERIFICATION_FILTERS.get(command)
        if pattern:
            lines = [line.strip() for line in str(output).splitlines() if re.fullmatch(pattern, line.strip())]
            visible[command] = "\n".join(lines) or "No matching configuration lines to display."
    return visible


def user_visible_command_outputs(outputs: dict | None) -> dict:
    return {
        command: _visible_vlan_lines(output) if _is_vlan_query(command) else output
        for command, output in (outputs or {}).items()
        if is_user_visible_state_command(command)
    }


def _is_vlan_query(command: str) -> bool:
    return command.strip().lower() == 'show configuration commands | match "vif"'


def _visible_vlan_lines(output) -> str:
    lines = [line for line in str(output).splitlines()
             if re.fullmatch(r"set interfaces ethernet \S+ vif \d+ (?:(?:address|description) .+|disable)", line)]
    return "\n".join(lines) or "No VLAN address, description or disable lines returned by this query."


def is_user_visible_state_command(command: str | None) -> bool:
    normalized = (command or "").strip().lower()
    if not normalized or normalized == "__full_session__":
        return False
    if _is_vlan_query(command):
        return True
    if "show configuration commands" in normalized:
        return False
    if "show configuration json" in normalized:
        return False
    return True


def _complete_outputs(outputs, commands=None):
    # A successful filter can legitimately return no matching configuration.
    return isinstance(outputs, dict) and bool(outputs) and all(
        isinstance(cmd, str) and isinstance(outputs.get(cmd), str) and (outputs[cmd].strip() or "| match " in cmd)
        for cmd in (commands if commands is not None else outputs)
    )


def state_available(state):
    return (state is not None and state.router_reachable is True
            and state.collection_status == "successful"
            and _complete_outputs(state.raw_command_outputs))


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
    if related_intent_type in ROUTE_INTENTS and "show configuration commands" not in commands and ROUTE_QUERY not in commands:
        commands.append(ROUTE_QUERY)
    if related_intent_type in WAN_DHCP_INTENTS and "show interfaces" not in commands:
        commands.append("show interfaces")
    if (related_intent_type in LAN_REMOVALS | WAN_DHCP_INTENTS or
            (collection_phase == "pre_generation" and related_intent_type in LAN_ADDITIONS)):
        if "show configuration commands" not in commands and ETHERNET_QUERY not in commands:
            commands.append(ETHERNET_QUERY)
    if related_intent_type in SSH_CHANGES and collection_phase in ("pre_generation", "post_deployment"):
        for query in (SSH_QUERY, FIREWALL_QUERY):
            if query not in commands:
                commands.append(query)
    if collection_phase == "pre_generation" and (related_intent_type in DHCP_DELETIONS or
            related_intent_type in ("configure_lan_dhcp_server", "configure_vlan_dhcp_server")):
        if DHCP_QUERY not in commands:
            commands.append(DHCP_QUERY)
    if related_intent_type in WAN_INTENTS:
        for query in ("show interfaces", "show ip route", ETHERNET_QUERY):
            if query not in commands:
                commands.append(query)
    if (related_intent_type in DNS_INTENTS or related_intent_type == "configure_wan_static") and DNS_QUERY not in commands:
        commands.append(DNS_QUERY)
    if collection_phase == "post_deployment" and related_intent_type:
        if "dhcp" in related_intent_type and "wan" not in related_intent_type and DHCP_QUERY not in commands:
            commands.append(DHCP_QUERY)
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
    if ssh_result.ok and not _complete_outputs(ssh_result.outputs, commands):
        ssh_result.success = False
        ssh_result.error = "Router state collection returned incomplete command output."
    extracted = extract_router_state_with_ai(ssh_result.outputs, ai_provider, ai_model) if ssh_result.ok else {}
    failure = extracted.get("error") if ssh_result.ok else "SSH collection failed before AI extraction."
    if failure:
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
        ai_extraction_notes=failure or extracted.get("ai_extraction_notes"),
    )
    db.add(state)
    db.commit()
    db.refresh(state)
    state.ssh_endpoint = (getattr(ssh_result, "local_ip", None), router.ssh_port, str(router.management_ip))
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
