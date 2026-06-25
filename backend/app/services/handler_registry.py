from .checks.dhcp_checks import dhcp_object_absent, dhcp_object_exists_before_delete, dhcp_pool_absent, dhcp_pool_present
from .checks.firewall_checks import firewall_rule_absent, firewall_rule_exists_before_delete, firewall_rule_present
from .checks.interface_checks import (
    interface_address_present,
    interface_dhcp_not_configured,
    interface_exists,
    wan_interface_has_dhcp_address_or_dhcp_config,
)
from .checks.nat_checks import (
    nat_multiple_networks_non_conflicting,
    nat_rule_absent,
    nat_rule_exists_before_delete,
    nat_rule_present,
    nat_source_masquerade_non_conflicting,
)
from .checks.route_checks import default_route_duplicate_or_different_next_hop, default_route_exists_before_delete, static_route_absent, static_route_exists_before_delete, static_route_present, wan_static_absent, wan_static_ip_default_route_and_dns_present
from .checks.ssh_checks import ssh_service_enabled
from .checks.vlan_checks import vlan_exists_before_delete, vlan_exists_or_subnet_overlap, vlan_id_available, vlan_present, vlan_subinterface_absent, vlan_subinterface_present
from .checks.generic_checks import run_generic_logic, run_generic_post_verification, run_generic_pre_generation


CHECK_HANDLERS = {
    "static_route_conflict_check": static_route_absent,
    "static_route_destination_absent": static_route_absent,
    "static_route_destination_and_next_hop_present": static_route_present,
    "static_route_exists_before_delete": static_route_exists_before_delete,
    "default_route_exists_before_delete": default_route_exists_before_delete,
    "default_route_duplicate_or_different_next_hop": default_route_duplicate_or_different_next_hop,
    "wan_static_ip_default_route_and_dns_present": wan_static_ip_default_route_and_dns_present,
    "wan_static_absent": wan_static_absent,
    "vlan_id_available": vlan_id_available,
    "vlan_present": vlan_present,
    "vlan_subinterface_present": vlan_subinterface_present,
    "vlan_exists_or_subnet_overlap": vlan_exists_or_subnet_overlap,
    "vlan_exists_before_delete": vlan_exists_before_delete,
    "vlan_missing": vlan_exists_before_delete,
    "vlan_missing_or_already_disabled": vlan_exists_before_delete,
    "vlan_missing_or_already_enabled": vlan_exists_before_delete,
    "vlan_subinterface_absent": vlan_subinterface_absent,
    "firewall_rule_absent": firewall_rule_absent,
    "firewall_rule_present": firewall_rule_present,
    "firewall_rule_exists_before_delete": firewall_rule_exists_before_delete,
    "nat_rule_absent": nat_rule_absent,
    "nat_rule_present": nat_rule_present,
    "nat_source_masquerade_non_conflicting": nat_source_masquerade_non_conflicting,
    "nat_rule_id_or_source_overlap": nat_multiple_networks_non_conflicting,
    "nat_rule_exists_before_delete": nat_rule_exists_before_delete,
    "interface_exists": interface_exists,
    "interface_address_present": interface_address_present,
    "interface_dhcp_already_configured": interface_dhcp_not_configured,
    "wan_interface_has_dhcp_address_or_dhcp_config": wan_interface_has_dhcp_address_or_dhcp_config,
    "ssh_service_enabled": ssh_service_enabled,
    "dhcp_pool_absent": dhcp_pool_absent,
    "dhcp_pool_present": dhcp_pool_present,
    "dhcp_object_exists_before_delete": dhcp_object_exists_before_delete,
    "dhcp_object_absent": dhcp_object_absent,
}


def run_handler(logic_type: str | None, state: dict, parameters: dict) -> dict:
    if not logic_type:
        return {"passed": True, "message": "No specific check handler was required."}
    handler = CHECK_HANDLERS.get(logic_type)
    if not handler:
        return run_generic_logic(logic_type, state, parameters)
    return handler(state, parameters)


def run_pre_generation_handler(logic_type: str | None, state: dict, parameters: dict, intent_type: str | None) -> dict:
    if not logic_type:
        return run_generic_pre_generation("generic_pre_generation", state, parameters, intent_type)
    handler = CHECK_HANDLERS.get(logic_type)
    if handler:
        return handler(state, parameters)
    return run_generic_pre_generation(logic_type, state, parameters, intent_type)


def run_post_verification_handler(logic_type: str | None, state: dict, parameters: dict, intent_type: str | None) -> dict:
    if intent_type == "delete_configure_wan_static_configuration":
        return wan_static_absent(state, parameters)
    if not logic_type:
        return run_generic_post_verification("generic_post_deployment", state, parameters, intent_type)
    handler = CHECK_HANDLERS.get(logic_type)
    if handler:
        return handler(state, parameters)
    return run_generic_post_verification(logic_type, state, parameters, intent_type)
