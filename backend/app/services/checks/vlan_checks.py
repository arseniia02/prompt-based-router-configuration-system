import json
import shlex
from ipaddress import IPv4Interface, ip_network
from .interface_checks import _interface_addresses


VIF_QUERY = 'show configuration commands | match "vif"'


def unsafe_vlan_removal(intent_type):
    # These legacy templates delete the entire vif, not the individual setting.
    guidance = {
        "delete_change_vlan_gateway_ip_configuration": "To replace the gateway, specify the new IP address and prefix.",
        "delete_disable_vlan_subinterface_configuration": "To restore the VLAN, request that it be enabled.",
        "delete_enable_vlan_subinterface_configuration": "To turn off the VLAN, request that it be disabled.",
        "delete_set_vlan_description_configuration": "Removing only the description is unsupported. You can set a new description.",
    }.get(intent_type)
    if guidance:
        return f"Blocked because this operation would delete the entire VLAN subinterface. {guidance}"


def vlan_gateway_change(state, parameters, *, precheck, endpoint=None):
    def fail(message):
        return {"passed": False, "message": message}

    parent = parameters.get("parent_interface")
    vid = str(parameters.get("vlan_id") or "")
    name = f"{parent}.{vid}"
    outputs = state.get("raw_command_outputs") or {}
    try:
        value = parameters["vlan_gateway_ip_cidr"]
        if "/" not in value:
            return fail("Provide the new IPv4 gateway with its prefix length.")
        new = IPv4Interface(value)
        if new.network.prefixlen < 31 and new.ip in (new.network.network_address, new.network.broadcast_address):
            return fail(f"{new} is not a usable gateway address.")
        rows = _interface_addresses(outputs["show interfaces"])
        record, _ = _vlan_evidence({"raw_command_outputs": {VIF_QUERY: outputs[VIF_QUERY]}}, parent, vid)
        if not record or name not in rows:
            return fail(f"Could not confirm VLAN {name} in the configuration and interface list.")
        addresses = {IPv4Interface(a) for a in record.get("address", []) if ":" not in a}
        if not addresses or addresses != rows[name]:
            return fail(f"Cannot confirm the configured and active IPv4 addresses on {name}.")
        if precheck:
            if len(addresses) != 1:
                return fail(f"{name} has multiple IPv4 addresses. A single existing gateway is required for automatic replacement.")
            old = next(iter(addresses))
            if old == new:
                return fail(f"{name} already uses {new}.")
            if endpoint and str(old.ip) == endpoint[2]:
                return fail("Cannot replace the active SSH management address.")
            for other, assigned in rows.items():
                if other != name and any(new.network.overlaps(ip.network) for ip in assigned):
                    return fail(f"{new.network} overlaps an address on {other}.")
            return {"passed": True, "message": f"Replace {old} with {new} on {name}.",
                    "details": {"previous_gateway": str(old)}}
        old = IPv4Interface(parameters["previous_gateway"])
    except (ValueError, KeyError, TypeError, AttributeError):
        return fail("Missing or invalid gateway parameters or VLAN evidence.")
    passed = new in addresses and old not in addresses
    return {"passed": passed, "message": f"Verified {new} on {name} and removal of {old}." if passed
            else f"Expected {new} on {name} with {old} removed. Found {', '.join(map(str, addresses))}.",
            "details": {"checked_values": [name, str(new)], "matched_values": [name, *map(str, addresses)],
                        "expected_post_state": f"{new} present, {old} absent"}}


def gateway_delete_command(parameters, old):
    return f"delete interfaces ethernet {parameters['parent_interface']} vif {parameters['vlan_id']} address '{old}'"


def _raw_text(state: dict) -> str:
    return "\n".join(str(value) for value in (state.get("raw_command_outputs") or {}).values()).lower()


def _vlan_evidence(state, parent, vid):
    """Use device data tied to this exact subinterface, never an AI-inferred match."""
    outputs = state.get("raw_command_outputs") or {}
    name = f"{parent}.{vid}"
    records = []
    for command, output in outputs.items():
        if command.strip() == "show configuration json":
            try:
                tree = json.loads(output) if isinstance(output, str) else output
                ethernet = tree["interfaces"]["ethernet"]
                vifs = ethernet[parent].get("vif", {})
                if isinstance(vifs, dict):
                    return vifs.get(vid), True
            except (ValueError, AttributeError, KeyError, TypeError):
                continue
        elif command.startswith("show configuration commands"):
            config = {}
            for line in str(output).splitlines():
                try:
                    tokens = shlex.split(line)
                except ValueError:
                    continue
                if tokens[:6] != ["set", "interfaces", "ethernet", parent, "vif", vid]:
                    continue
                config["exists"] = True
                if tokens[6:] == ["disable"]:
                    config["disable"] = True
                if len(tokens) >= 8 and tokens[6] == "address":
                    config.setdefault("address", []).append(tokens[7])
                if len(tokens) >= 8 and tokens[6] == "description":
                    config["description"] = " ".join(tokens[7:])
            if config:
                records.append(config)
        elif command.strip() == "show interfaces":
            for line in str(output).splitlines():
                parts = line.split(None, 6)
                if len(parts) >= 2 and parts[0] == name:
                    records.append({"address": parts[1], "description": parts[6] if len(parts) == 7 else ""})
    return (records[0] if records else None), False


def vlan_subinterface_present(state: dict, parameters: dict) -> dict:
    parent = parameters.get("parent_interface") or parameters.get("interface")
    vid = str(parameters.get("vlan_id") or "")
    cidr = parameters.get("vlan_gateway_ip_cidr")
    description = parameters.get("vlan_description")
    record, complete = _vlan_evidence(state, parent, vid)
    found = isinstance(record, dict)
    record = record if found else {}
    addresses = record.get("address") or []
    if not isinstance(addresses, list):
        addresses = [addresses]
    missing = []
    if not found:
        missing.append(f"interface {parent}.{vid}")
    if cidr and cidr not in addresses:
        missing.append(f"address {cidr}")
    if description and description != record.get("description"):
        missing.append(f"description {description}")
    return {
        "passed": not missing,
        "message": ("Could not confirm " + ", ".join(missing) + ".") if missing
                   else f"Verified {parent}.{vid} and all requested VLAN settings.",
        "details": {"requested_vlan_id": vid, "requested_parent_interface": parent,
                    "requested_cidr": cidr, "interface_object_found": found,
                    "complete_config": complete, "missing": missing},
    }


def vlan_admin_state(state, parameters, *, disabled, precheck=False):
    parent = parameters.get("parent_interface") or parameters.get("interface")
    vid = str(parameters.get("vlan_id") or "")
    name = f"{parent}.{vid}"
    outputs = state.get("raw_command_outputs") or {}
    config = {cmd: value for cmd, value in outputs.items()
              if cmd.strip() in ('show configuration commands | match "vif"',
                                 "show configuration commands", "show configuration json")}
    record, _ = _vlan_evidence({"raw_command_outputs": config}, parent, vid)
    if not isinstance(record, dict):
        return {"passed": False, "message": f"Could not confirm VLAN subinterface {name}."}
    # VyOS represents a configured disable flag as an empty JSON object.
    actual = "disabled" if "disable" in record else "enabled"
    expected = "disabled" if disabled else "enabled"
    if precheck:
        return {"passed": actual != expected, "message": (
            f"{name} is already {actual}." if actual == expected else f"{name} can be {expected}."
        )}
    return {
        "passed": actual == expected,
        "message": f"{name} is administratively {actual}. Expected {expected}.",
        "details": {"checked_values": [name, expected], "matched_values": [name, actual],
                    "expected_post_state": expected},
    }


def vlan_exists_before_delete(state: dict, parameters: dict) -> dict:
    parent = parameters.get("parent_interface") or parameters.get("interface")
    record, _ = _vlan_evidence(state, parent, str(parameters.get("vlan_id")))
    if isinstance(record, dict):
        return {"passed": True, "message": "VLAN subinterface exists and can be deleted."}
    return {"passed": False, "message": "VLAN subinterface was not confirmed; delete cannot proceed."}


def vlan_subinterface_absent(state: dict, parameters: dict) -> dict:
    parent = parameters.get("parent_interface") or parameters.get("interface")
    record, complete = _vlan_evidence(state, parent, str(parameters.get("vlan_id")))
    passed = complete and record is None
    return {"passed": passed, "message": "VLAN subinterface is absent." if passed
            else "The VLAN still exists or its removal could not be verified."}


def vlan_exists_or_subnet_overlap(state: dict, parameters: dict) -> dict:
    vlan_id = str(parameters.get("vlan_id"))
    requested_cidr = parameters.get("vlan_gateway_ip_cidr")
    vlans = state.get("vlans_data", {}).get("vlans", [])
    existing_vlan = any(str(vlan.get("vlan_id")) == vlan_id for vlan in vlans if isinstance(vlan, dict))
    existing_networks = _collect_cidrs([
        state.get("interfaces_data"),
        state.get("vlans_data"),
    ])
    overlap = _find_overlap(requested_cidr, existing_networks)
    raw = _raw_text(state)
    raw_vlan_found = bool(vlan_id and f"vif {vlan_id}" in raw)
    raw_cidr_found = bool(requested_cidr and str(requested_cidr).lower() in raw)
    existing_vlan = existing_vlan or raw_vlan_found

    details = {
        "requested_vlan_id": vlan_id,
        "requested_cidr": requested_cidr,
        "existing_vlan_found": existing_vlan,
        "raw_vlan_found": raw_vlan_found,
        "raw_cidr_found": raw_cidr_found,
        "overlapping_cidr": overlap,
        "checked_existing_cidrs": existing_networks,
    }
    if existing_vlan:
        return {"passed": False, "message": f"VLAN {vlan_id} already exists in extracted router state.", "details": details}
    if raw_cidr_found:
        return {"passed": False, "message": f"Requested VLAN gateway address {requested_cidr} already appears in collected router output.", "details": details}
    if overlap:
        return {"passed": False, "message": f"Requested subnet overlaps with existing router network {overlap}.", "details": details}
    return {
        "passed": True,
        "message": f"Extracted router state does not show VLAN {vlan_id} or an overlapping subnet for {requested_cidr}.",
        "details": details,
    }


def _collect_cidrs(value) -> list[str]:
    cidrs: list[str] = []
    if isinstance(value, dict):
        for item in value.values():
            cidrs.extend(_collect_cidrs(item))
    elif isinstance(value, list):
        for item in value:
            cidrs.extend(_collect_cidrs(item))
    elif isinstance(value, str) and "/" in value:
        try:
            cidrs.append(str(ip_network(value, strict=False)))
        except ValueError:
            pass
    return sorted(set(cidrs))


def _find_overlap(requested_cidr: str | None, existing_cidrs: list[str]) -> str | None:
    if not requested_cidr:
        return None
    try:
        requested = ip_network(requested_cidr, strict=False)
    except ValueError:
        return None
    for existing_cidr in existing_cidrs:
        try:
            existing = ip_network(existing_cidr, strict=False)
        except ValueError:
            continue
        if requested.overlaps(existing):
            return existing_cidr
    return None
