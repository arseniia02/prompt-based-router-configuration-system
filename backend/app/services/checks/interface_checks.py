def _raw_text(state: dict) -> str:
    return "\n".join(str(value) for value in (state.get("raw_command_outputs") or {}).values()).lower()


def interface_exists(state: dict, parameters: dict) -> dict:
    name = parameters.get("interface_name") or parameters.get("interface")
    interfaces = state.get("interfaces_data", {}).get("interfaces", [])
    exists = any(item.get("name") == name for item in interfaces if isinstance(item, dict))
    exists = exists or bool(name and str(name).lower() in _raw_text(state))
    return {"passed": exists, "message": "Interface exists." if exists else "Interface does not exist."}


def interface_address_present(state: dict, parameters: dict) -> dict:
    name = parameters.get("interface_name") or parameters.get("interface")
    address = parameters.get("ip_address") or parameters.get("address")
    interfaces = state.get("interfaces_data", {}).get("interfaces", [])
    exists = any(item.get("name") == name and address in item.get("addresses", []) for item in interfaces if isinstance(item, dict))
    raw = _raw_text(state)
    exists = exists or bool(name and address and str(name).lower() in raw and str(address).lower() in raw)
    return {"passed": exists, "message": "Expected interface address is present." if exists else "Expected interface address is missing."}


def interface_dhcp_not_configured(state: dict, parameters: dict) -> dict:
    interface = parameters.get("wan_interface") or parameters.get("interface_name") or parameters.get("interface")
    if not interface:
        return {"passed": False, "message": "WAN interface parameter is missing."}

    raw = _raw_text(state)
    interface_line = _find_interface_line(raw, interface)
    config_has_dhcp = f"set interfaces ethernet {str(interface).lower()} address dhcp" in raw
    interface_has_address = _interface_line_has_ip_address(interface_line)

    passed = not config_has_dhcp and not interface_has_address
    return {
        "passed": passed,
        "message": (
            f"Interface {interface} is present and does not already show DHCP or an assigned address."
            if passed
            else f"Interface {interface} already appears to have DHCP or an assigned address."
        ),
        "details": {
            "interface": interface,
            "config_has_dhcp": config_has_dhcp,
            "interface_has_address": interface_has_address,
            "interface_line": interface_line,
        },
    }


def wan_interface_has_dhcp_address_or_dhcp_config(state: dict, parameters: dict) -> dict:
    interface = parameters.get("wan_interface") or parameters.get("interface_name") or parameters.get("interface")
    if not interface:
        return {"passed": False, "message": "WAN interface parameter is missing."}

    raw = _raw_text(state)
    interface_line = _find_interface_line(raw, interface)
    config_has_dhcp = f"set interfaces ethernet {str(interface).lower()} address dhcp" in raw
    interface_has_address = _interface_line_has_ip_address(interface_line)

    passed = config_has_dhcp or interface_has_address
    return {
        "passed": passed,
        "message": (
            f"WAN interface {interface} shows DHCP configuration or a received address."
            if passed
            else f"WAN interface {interface} does not show DHCP configuration or a received address."
        ),
        "details": {
            "interface": interface,
            "config_has_dhcp": config_has_dhcp,
            "interface_has_address": interface_has_address,
            "interface_line": interface_line,
        },
    }


def _find_interface_line(raw_text: str, interface: str) -> str:
    prefix = str(interface).lower()
    for line in raw_text.splitlines():
        stripped = line.strip()
        if stripped == prefix or stripped.startswith(prefix + " "):
            return stripped
    return ""


def _interface_line_has_ip_address(line: str) -> bool:
    if not line:
        return False
    parts = line.split()
    if len(parts) < 2:
        return False
    address = parts[1]
    return address != "-" and bool(address)
