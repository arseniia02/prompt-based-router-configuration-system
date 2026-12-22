from functools import partial

from .checks.dhcp_checks import (
    DHCP_DELETIONS, check_dhcp_deletion, dhcp_configuration_present, dhcp_range_change,
    dhcp_subnet_available, dhcp_subnet_removal,
)
from .checks.dns_checks import DNS_INTENTS, check_dns
from .checks.firewall_checks import check_firewall, is_firewall_change
from .checks.interface_checks import INTERFACE_INTENTS, check_interface
from .checks.nat_checks import NAT_INTENTS, check_nat
from .checks.route_checks import ROUTE_INTENTS, WAN_INTENTS, check_route, check_wan
from .checks.ssh_checks import MANAGEMENT_INTENTS, check_management
from .checks.vlan_checks import (
    vlan_admin_state, vlan_exists_before_delete, vlan_exists_or_subnet_overlap,
    vlan_gateway_change, vlan_subinterface_absent, vlan_subinterface_present,
)


CHECK_HANDLERS = {
    "vlan_subinterface_present": vlan_subinterface_present,
    "vlan_exists_or_subnet_overlap": vlan_exists_or_subnet_overlap,
    "vlan_exists_before_delete": vlan_exists_before_delete,
    "vlan_missing": vlan_exists_before_delete,
    "vlan_missing_or_already_disabled": partial(vlan_admin_state, disabled=True, precheck=True),
    "vlan_missing_or_already_enabled": partial(vlan_admin_state, disabled=False, precheck=True),
    "vlan_subinterface_disabled": partial(vlan_admin_state, disabled=True),
    "vlan_subinterface_enabled": partial(vlan_admin_state, disabled=False),
    "vlan_subinterface_absent": vlan_subinterface_absent,
    "dhcp_range_conflict": partial(dhcp_range_change, precheck=True),
    "dhcp_range_updated": partial(dhcp_range_change, precheck=False),
    "dhcp_subnet_missing": partial(dhcp_subnet_removal, precheck=True),
    "dhcp_subnet_absent": partial(dhcp_subnet_removal, precheck=False),
    "dhcp_subnet_and_range_present": partial(dhcp_configuration_present, domain="lan"),
    "vlan_dhcp_subnet_and_gateway_present": partial(dhcp_configuration_present, domain="vlan"),
}


def run_pre_generation_handler(logic_type: str | None, state: dict, parameters: dict, intent_type: str | None, commands=(), endpoint=None) -> dict:
    if intent_type in DHCP_DELETIONS:
        return check_dhcp_deletion(state, parameters, intent_type, precheck=True)
    if intent_type in DNS_INTENTS:
        return check_dns(state, parameters, intent_type, precheck=True)
    if intent_type in NAT_INTENTS:
        return check_nat(state, parameters, intent_type, precheck=True)
    if intent_type in WAN_INTENTS:
        return check_wan(state, parameters, intent_type, precheck=True, endpoint=endpoint)
    if intent_type in ROUTE_INTENTS:
        return check_route(state, parameters, intent_type, precheck=True)
    if logic_type == "vlan_subnet_overlap" and intent_type == "change_vlan_gateway_ip":
        return vlan_gateway_change(state, parameters, precheck=True, endpoint=endpoint)
    if intent_type in INTERFACE_INTENTS:
        return check_interface(state, parameters, intent_type, endpoint, precheck=True)
    if intent_type in MANAGEMENT_INTENTS:
        return check_management(state, parameters, intent_type, endpoint, precheck=True)
    if is_firewall_change(commands):
        return check_firewall(state, commands, intent_type, precheck=True, endpoint=endpoint)
    if logic_type == "dhcp_subnet_overlap_or_range_conflict":
        domain = "vlan" if intent_type == "configure_vlan_dhcp_server" else "lan"
        return dhcp_subnet_available(state, parameters, domain=domain)
    if logic_type == "vlan_missing" and intent_type == "set_vlan_description":
        target = {key: value for key, value in parameters.items() if key != "vlan_description"}
        result = vlan_subinterface_present(state, target)
        result["message"] = (
            "The specified VLAN subinterface exists and its description can be updated."
            if result["passed"] else "The specified VLAN subinterface does not exist. Its description cannot be updated."
        )
        return result
    handler = CHECK_HANDLERS.get(logic_type)
    if handler:
        return handler(state, parameters)
    return {"passed": False, "message": "No pre-generation validation handler is registered for this operation."}


def run_post_verification_handler(logic_type: str | None, state: dict, parameters: dict, intent_type: str | None, commands=(), endpoint=None) -> dict:
    if intent_type in DHCP_DELETIONS:
        return check_dhcp_deletion(state, parameters, intent_type, precheck=False)
    if intent_type in DNS_INTENTS:
        return check_dns(state, parameters, intent_type, precheck=False)
    if intent_type in NAT_INTENTS:
        return check_nat(state, parameters, intent_type, precheck=False)
    if intent_type in WAN_INTENTS:
        return check_wan(state, parameters, intent_type, precheck=False)
    if intent_type in ROUTE_INTENTS:
        return check_route(state, parameters, intent_type, precheck=False)
    if intent_type == "set_vlan_description" or logic_type == "vlan_description_updated":
        target = {key: parameters.get(key) for key in ("parent_interface", "vlan_id", "vlan_description")}
        description = target["vlan_description"]
        if not (target["parent_interface"] and target["vlan_id"] and isinstance(description, str) and description.strip()):
            return {"passed": False, "message": "Missing parent interface, VLAN ID or expected description."}
        return vlan_subinterface_present(state, target)
    if logic_type == "vlan_gateway_ip_updated":
        return vlan_gateway_change(state, parameters, precheck=False)
    if intent_type in INTERFACE_INTENTS:
        return check_interface(state, parameters, intent_type, endpoint, precheck=False)
    if intent_type in MANAGEMENT_INTENTS:
        return check_management(state, parameters, intent_type, endpoint, precheck=False)
    if is_firewall_change(commands):
        return check_firewall(state, commands, intent_type, precheck=False, endpoint=endpoint)
    handler = CHECK_HANDLERS.get(logic_type)
    if handler:
        return handler(state, parameters)
    return {"passed": False, "message": "No post-deployment verification handler is registered for this operation."}
