def _raw_text(state: dict) -> str:
    return "\n".join(str(value) for value in (state.get("raw_command_outputs") or {}).values()).lower()


def static_route_absent(state: dict, parameters: dict) -> dict:
    destination = parameters.get("destination_cidr")
    routes = state.get("routing_data", {}).get("static_routes", [])
    exists = any(route.get("destination_cidr") == destination for route in routes if isinstance(route, dict))
    exists = exists or bool(destination and destination.lower() in _raw_text(state))
    return {"passed": not exists, "message": "Static route destination is available." if not exists else "Static route already exists."}


def static_route_present(state: dict, parameters: dict) -> dict:
    destination = parameters.get("destination_cidr")
    next_hop = parameters.get("next_hop")
    routes = state.get("routing_data", {}).get("static_routes", [])
    exists = any(
        route.get("destination_cidr") == destination and route.get("next_hop") == next_hop
        for route in routes
        if isinstance(route, dict)
    )
    raw = _raw_text(state)
    exists = exists or bool(destination and destination.lower() in raw and (not next_hop or next_hop.lower() in raw))
    return {"passed": exists, "message": "Expected static route is present." if exists else "Expected static route is missing."}


def static_route_exists_before_delete(state: dict, parameters: dict) -> dict:
    destination = parameters.get("destination_cidr") or "0.0.0.0/0"
    routes = state.get("routing_data", {}).get("static_routes", [])
    default_route = state.get("routing_data", {}).get("default_route")
    exists = any(route.get("destination_cidr") == destination for route in routes if isinstance(route, dict))
    if destination == "0.0.0.0/0" and default_route:
        exists = True
    exists = exists or bool(destination and destination.lower() in _raw_text(state))
    return {"passed": exists, "message": "Route exists and can be deleted." if exists else "Route is missing; delete cannot proceed."}


def default_route_exists_before_delete(state: dict, parameters: dict) -> dict:
    return static_route_exists_before_delete(state, {"destination_cidr": "0.0.0.0/0", **parameters})



def default_route_duplicate_or_different_next_hop(state: dict, parameters: dict) -> dict:
    wan_interface = str(parameters.get("wan_interface") or "").strip()
    wan_ip_cidr = str(parameters.get("wan_ip_cidr") or "").strip()
    gateway = str(parameters.get("isp_gateway") or parameters.get("default_gateway") or "").strip()

    requested_ip_present = _interface_address_present_in_state(state, wan_interface, wan_ip_cidr)
    interface_ip = _interface_address_from_state(state, wan_interface)
    different_interface_ip = bool(interface_ip and wan_ip_cidr and interface_ip != wan_ip_cidr)

    default_hops = _default_route_next_hops(state)
    same_default_route = bool(gateway and gateway.lower() in default_hops)
    different_default_route = bool(gateway and default_hops and gateway.lower() not in default_hops)

    if different_interface_ip:
        return {
            "passed": False,
            "message": f"WAN interface {wan_interface} already has a different address ({interface_ip}); requested {wan_ip_cidr}.",
            "details": {
                "requested_wan_interface": wan_interface,
                "requested_wan_ip_cidr": wan_ip_cidr,
                "existing_wan_ip_cidr": interface_ip,
                "requested_gateway": gateway,
                "existing_default_route_next_hops": sorted(default_hops),
                "conflict_reason": "different_interface_address",
            },
        }

    if different_default_route:
        return {
            "passed": False,
            "message": f"A default route already exists with a different next hop; requested {gateway}.",
            "details": {
                "requested_wan_interface": wan_interface,
                "requested_wan_ip_cidr": wan_ip_cidr,
                "requested_gateway": gateway,
                "existing_default_route_next_hops": sorted(default_hops),
                "conflict_reason": "different_default_route_next_hop",
            },
        }

    if requested_ip_present and same_default_route:
        return {
            "passed": False,
            "message": f"WAN static configuration already exists for {wan_interface} with {wan_ip_cidr} and default route {gateway}; deployment is not needed.",
            "details": {
                "requested_wan_interface": wan_interface,
                "requested_wan_ip_cidr": wan_ip_cidr,
                "requested_gateway": gateway,
                "existing_default_route_next_hops": sorted(default_hops),
                "conflict_reason": "same_wan_static_object_already_configured",
            },
        }

    return {
        "passed": True,
        "message": f"No conflicting WAN static address or default route was found for {wan_interface}.",
        "details": {
            "requested_wan_interface": wan_interface,
            "requested_wan_ip_cidr": wan_ip_cidr,
            "requested_gateway": gateway,
            "existing_wan_ip_cidr": interface_ip,
            "existing_default_route_next_hops": sorted(default_hops),
            "conflict_reason": None,
        },
    }


def wan_static_ip_default_route_and_dns_present(state: dict, parameters: dict) -> dict:
    wan_interface = str(parameters.get("wan_interface") or "").strip()
    wan_ip_cidr = str(parameters.get("wan_ip_cidr") or "").strip()
    gateway = str(parameters.get("isp_gateway") or parameters.get("default_gateway") or "").strip()
    dns_servers = parameters.get("dns_servers") or []
    if isinstance(dns_servers, str):
        dns_servers = [dns_servers]
    raw = _raw_text(state)

    ip_present = _interface_address_present_in_state(state, wan_interface, wan_ip_cidr)
    gateway_present = bool(gateway and gateway.lower() in _default_route_next_hops(state)) or bool(gateway and gateway.lower() in raw and "0.0.0.0/0" in raw)
    missing_dns = [str(item) for item in dns_servers if str(item).strip() and str(item).lower() not in raw]
    dns_ok = not missing_dns
    passed = ip_present and gateway_present and dns_ok

    return {
        "passed": passed,
        "message": (
            f"WAN static configuration is present on {wan_interface} with {wan_ip_cidr}, default route {gateway}, and expected DNS values."
            if passed
            else "WAN static post-deployment verification did not find all expected interface, default route, or DNS values."
        ),
        "details": {
            "requested_wan_interface": wan_interface,
            "requested_wan_ip_cidr": wan_ip_cidr,
            "requested_gateway": gateway,
            "ip_present": ip_present,
            "gateway_present": gateway_present,
            "missing_dns_servers": missing_dns,
        },
    }


def wan_static_absent(state: dict, parameters: dict) -> dict:
    wan_interface = str(parameters.get("wan_interface") or "").strip()
    wan_ip_cidr = str(parameters.get("wan_ip_cidr") or "").strip()
    gateway = str(parameters.get("isp_gateway") or parameters.get("default_gateway") or "").strip()
    raw = _raw_text(state)

    ip_present = _interface_address_present_in_state(state, wan_interface, wan_ip_cidr)
    gateway_present = bool(gateway and gateway.lower() in _default_route_next_hops(state)) or bool(gateway and gateway.lower() in raw and "0.0.0.0/0" in raw)
    matched = []
    if ip_present and wan_ip_cidr:
        matched.append(wan_ip_cidr)
    if gateway_present and gateway:
        matched.append(gateway)
    passed = not matched

    return {
        "passed": passed,
        "message": (
            "WAN static delete verification passed; the configured address/default-route values are absent."
            if passed
            else f"WAN static delete verification failed; collected router output still contains {', '.join(matched)}."
        ),
        "details": {
            "requested_wan_interface": wan_interface,
            "requested_wan_ip_cidr": wan_ip_cidr,
            "requested_gateway": gateway,
            "matched_values": matched,
            "expected_post_state": "wan_static_values_absent_after_delete",
        },
    }


def _interface_address_present_in_state(state: dict, interface: str, address: str) -> bool:
    if not interface or not address:
        return False
    interface_lower = interface.lower()
    address_lower = address.lower()
    interfaces = state.get("interfaces_data", {}).get("interfaces", [])
    for item in interfaces:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or item.get("interface") or "").lower()
        addresses = item.get("addresses") or item.get("ip_addresses") or item.get("address") or []
        if isinstance(addresses, str):
            addresses = [addresses]
        if name == interface_lower and any(str(value).lower() == address_lower for value in addresses):
            return True
    raw = _raw_text(state)
    return bool(
        f"set interfaces ethernet {interface_lower} address '{address_lower}'" in raw
        or f"set interfaces ethernet {interface_lower} address {address_lower}" in raw
        or _interface_address_from_state(state, interface_lower).lower() == address_lower
    )


def _interface_address_from_state(state: dict, interface: str) -> str:
    if not interface:
        return ""
    interface_lower = interface.lower()
    interfaces = state.get("interfaces_data", {}).get("interfaces", [])
    for item in interfaces:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or item.get("interface") or "").lower()
        if name != interface_lower:
            continue
        addresses = item.get("addresses") or item.get("ip_addresses") or item.get("address") or []
        if isinstance(addresses, str):
            addresses = [addresses]
        for value in addresses:
            value = str(value).strip()
            if value and value != "-":
                return value
    raw = _raw_text(state)
    for line in raw.splitlines():
        stripped = line.strip()
        if not (stripped == interface_lower or stripped.startswith(interface_lower + " ")):
            continue
        parts = stripped.split()
        if len(parts) > 1 and parts[1] != "-":
            return parts[1]
    return ""


def _default_route_next_hops(state: dict) -> set[str]:
    hops: set[str] = set()
    routing = state.get("routing_data", {}) or {}
    default_route = routing.get("default_route")
    if isinstance(default_route, dict):
        for key in ("next_hop", "gateway", "via"):
            value = default_route.get(key)
            if value:
                hops.add(str(value).lower())
    elif default_route:
        hops.update(_extract_ipv4_values(str(default_route)))

    for route in routing.get("static_routes", []) or []:
        if not isinstance(route, dict):
            continue
        destination = str(route.get("destination_cidr") or route.get("destination") or "")
        if destination != "0.0.0.0/0":
            continue
        for key in ("next_hop", "gateway", "via"):
            value = route.get(key)
            if value:
                hops.add(str(value).lower())

    raw = _raw_text(state)
    for line in raw.splitlines():
        lower = line.lower()
        if "0.0.0.0/0" not in lower and "default" not in lower:
            continue
        if "next-hop" in lower or " via " in lower or "0.0.0.0/0" in lower:
            hops.update(_extract_ipv4_values(lower))
    return {hop for hop in hops if hop != "0.0.0.0"}


def _extract_ipv4_values(text: str) -> set[str]:
    import re

    return set(re.findall(r"(?<!\d)(?:\d{1,3}\.){3}\d{1,3}(?!\d)", text))
