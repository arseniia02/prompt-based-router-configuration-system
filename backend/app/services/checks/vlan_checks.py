from ipaddress import ip_network


def _raw_text(state: dict) -> str:
    return "\n".join(str(value) for value in (state.get("raw_command_outputs") or {}).values()).lower()


def vlan_id_available(state: dict, parameters: dict) -> dict:
    vlan_id = str(parameters.get("vlan_id"))
    vlans = state.get("vlans_data", {}).get("vlans", [])
    exists = any(str(vlan.get("vlan_id")) == vlan_id for vlan in vlans if isinstance(vlan, dict))
    raw = _raw_text(state)
    parent_interface = parameters.get("parent_interface") or parameters.get("interface")
    requested_cidr = parameters.get("vlan_gateway_ip_cidr")
    exists = exists or bool(vlan_id and f"vif {vlan_id}" in raw)
    if parent_interface and vlan_id:
        exists = exists or f"{parent_interface}.{vlan_id}".lower() in raw
    if requested_cidr:
        exists = exists or str(requested_cidr).lower() in raw
    return {"passed": not exists, "message": "VLAN ID is available." if not exists else "VLAN ID already exists."}


def vlan_present(state: dict, parameters: dict) -> dict:
    vlan_id = str(parameters.get("vlan_id") or "")
    parent_interface = parameters.get("parent_interface") or parameters.get("interface")
    vlans = state.get("vlans_data", {}).get("vlans", [])
    interfaces = state.get("interfaces_data", {}).get("interfaces", [])

    structured_vlan = any(
        str(vlan.get("vlan_id")) == vlan_id
        and (not parent_interface or str(vlan.get("parent_interface") or vlan.get("interface") or "") in {"", str(parent_interface)})
        for vlan in vlans
        if isinstance(vlan, dict)
    )

    expected_interface_names = {
        f"{parent_interface}.{vlan_id}" if parent_interface and vlan_id else None,
        f"{parent_interface}v{vlan_id}" if parent_interface and vlan_id else None,
    }
    expected_interface_names.discard(None)
    structured_interface = any(
        str(interface.get("name") or interface.get("interface") or "") in expected_interface_names
        for interface in interfaces
        if isinstance(interface, dict)
    )

    raw = _raw_text(state)
    raw_match = bool(vlan_id and f"vif {vlan_id}" in raw)
    if parent_interface and vlan_id:
        raw_match = raw_match or f"{parent_interface}.{vlan_id}".lower() in raw
        raw_match = raw_match and str(parent_interface).lower() in raw

    exists = structured_vlan or structured_interface or raw_match
    return {"passed": exists, "message": "Expected VLAN is present." if exists else "Expected VLAN is missing."}


def vlan_subinterface_present(state: dict, parameters: dict) -> dict:
    vlan_id = str(parameters.get("vlan_id"))
    parent_interface = parameters.get("parent_interface") or parameters.get("interface")
    requested_cidr = parameters.get("vlan_gateway_ip_cidr")
    vlans = state.get("vlans_data", {}).get("vlans", [])
    interfaces = state.get("interfaces_data", {}).get("interfaces", [])

    vlan_match = None
    for vlan in vlans if isinstance(vlans, list) else []:
        if isinstance(vlan, dict) and str(vlan.get("vlan_id")) == vlan_id:
            vlan_match = vlan
            break

    interface_match = None
    expected_names = {
        f"{parent_interface}.{vlan_id}" if parent_interface and vlan_id else None,
        f"{parent_interface}v{vlan_id}" if parent_interface and vlan_id else None,
        str(parent_interface) if parent_interface else None,
    }
    expected_names.discard(None)
    for interface in interfaces if isinstance(interfaces, list) else []:
        if not isinstance(interface, dict):
            continue
        name = str(interface.get("name") or interface.get("interface") or "")
        addresses = interface.get("addresses") or interface.get("address") or []
        if isinstance(addresses, str):
            addresses = [addresses]
        if name in expected_names or (requested_cidr and requested_cidr in addresses):
            interface_match = interface
            break

    raw_outputs = state.get("raw_command_outputs") or {}
    raw_text = "\n".join(str(value) for value in raw_outputs.values()).lower()
    raw_match = (
        bool(vlan_id and f"vif {vlan_id}".lower() in raw_text)
        and (not parent_interface or str(parent_interface).lower() in raw_text)
        and (not requested_cidr or str(requested_cidr).lower() in raw_text)
    )
    description = parameters.get("vlan_description")
    if raw_match and description:
        raw_match = str(description).lower() in raw_text

    passed = bool(vlan_match or interface_match or raw_match)
    details = {
        "requested_vlan_id": vlan_id,
        "requested_parent_interface": parent_interface,
        "requested_cidr": requested_cidr,
        "vlan_object_found": bool(vlan_match),
        "interface_object_found": bool(interface_match),
        "raw_output_match_found": bool(raw_match),
    }
    if passed:
        return {
            "passed": True,
            "message": f"Post-deployment state shows VLAN {vlan_id} or its subinterface details on {parent_interface}.",
            "details": details,
        }
    return {
        "passed": False,
        "message": f"Post-deployment state did not show VLAN {vlan_id} on {parent_interface}.",
        "details": details,
    }


def vlan_exists_before_delete(state: dict, parameters: dict) -> dict:
    result = vlan_subinterface_present(state, parameters)
    return {
        "passed": result.get("passed"),
        "message": "VLAN subinterface exists and can be deleted." if result.get("passed") else "VLAN subinterface is missing; delete cannot proceed.",
    }


def vlan_subinterface_absent(state: dict, parameters: dict) -> dict:
    result = vlan_subinterface_present(state, parameters)
    return {
        "passed": not result.get("passed"),
        "message": "VLAN subinterface is absent." if not result.get("passed") else "VLAN subinterface still exists.",
    }


def vlan_exists_or_subnet_overlap(state: dict, parameters: dict) -> dict:
    vlan_id = str(parameters.get("vlan_id"))
    requested_cidr = parameters.get("vlan_gateway_ip_cidr")
    vlans = state.get("vlans_data", {}).get("vlans", [])
    existing_vlan = any(str(vlan.get("vlan_id")) == vlan_id for vlan in vlans if isinstance(vlan, dict))
    existing_networks = _collect_cidrs(state)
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
