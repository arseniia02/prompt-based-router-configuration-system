import re
import shlex
from ipaddress import IPv4Interface


ADMIN_INTENTS = {"enable_interface", "disable_interface", "delete_enable_interface_configuration",
                 "delete_disable_interface_configuration"}
LAN_ADDITIONS = {"configure_lan_interface", "create_separate_lan_segment"}
LAN_REMOVALS = {"remove_lan_segment", "delete_configure_lan_interface_configuration",
                "delete_create_separate_lan_segment_configuration", "delete_remove_lan_segment_configuration"}
WAN_DHCP_INTENTS = {"configure_wan_dhcp", "delete_configure_wan_dhcp_configuration"}
INTERFACE_INTENTS = ADMIN_INTENTS | LAN_ADDITIONS | LAN_REMOVALS | WAN_DHCP_INTENTS
ETHERNET_QUERY = 'show configuration commands | match "interfaces ethernet"'


def _interface_addresses(output):
    """Keep continuation addresses with their interface, including VLANs."""
    addresses = {}
    current = None
    for line in output.splitlines():
        parts = line.split()
        if len(parts) >= 6 and re.fullmatch(r"[AudD]/[AudD]", parts[5]):
            current, value = parts[:2]
            addresses[current] = set()
        elif current and len(parts) == 1 and "/" in parts[0]:
            value = parts[0]
        else:
            current = None
            continue
        if "/" in value and ":" not in value:
            addresses[current].add(IPv4Interface(value))
    return addresses


def check_interface(state, parameters, intent, endpoint, *, precheck):
    def fail(message):
        return {"passed": False, "message": message}

    outputs = state.get("raw_command_outputs") or {}
    lan = intent in ("configure_lan_interface", "delete_configure_lan_interface_configuration")
    name = parameters.get("wan_interface" if intent in WAN_DHCP_INTENTS else "lan_interface" if lan else "interface")
    try:
        table = outputs.get("show interfaces")
        rows = _interface_addresses(table if isinstance(table, str) else "")
        if name not in rows or "." in name:
            return fail(f"Physical interface {name} was not confirmed.")
        if intent in WAN_DHCP_INTENTS:
            if not re.fullmatch(r"eth[0-9]+", name):
                return fail("Specify a physical Ethernet WAN interface.")
            return _check_wan_dhcp(outputs, name, rows[name], intent, endpoint, precheck)
        if intent in ADMIN_INTENTS:
            # Both deletion templates remove the disable flag.
            disabled = intent == "disable_interface"
            if not precheck:
                return interface_admin_state(state, parameters, disabled=disabled)
            if disabled and endpoint and any(
                str(ip.ip) == endpoint[2] for key, values in rows.items()
                if key == name or key.startswith(name + ".") for ip in values
            ):
                return fail(f"Cannot disable {name} because it carries the SSH management connection.")
            before = interface_admin_state(state, parameters, disabled=not disabled)
            if not before["passed"]:
                if before.get("details"):
                    return fail(f"{name} is already {'disabled' if disabled else 'enabled'}.")
                return fail(before["message"])
            return {"passed": True, "message": f"{name} can be {'disabled' if disabled else 'enabled'}."}

        value = parameters["lan_ip_cidr" if lan else "segment_gateway_ip_cidr"]
        if "/" not in value:
            return fail("An IPv4 address with prefix length is required.")
        address = IPv4Interface(value)
        network = address.network
        label = f"{address} on {name}"
        if not precheck and intent in LAN_ADDITIONS:
            if address not in rows[name]:
                return fail(f"Could not confirm {label}.")
            route = rf"^\s*C[>*]*\s+{re.escape(str(network))}\s+is directly connected,\s+{re.escape(name)}(?:,|\s|$)"
            if not re.search(route, outputs.get("show ip route") or "", re.M):
                return fail(f"No connected route for {network} on {name}.")
            evidence = [name, str(address), str(network)]
            return {"passed": True, "message": f"Verified {label} and its connected route.",
                    "details": {"checked_values": evidence, "matched_values": evidence,
                                "expected_post_state": "address and connected route present"}}

        config = outputs.get(ETHERNET_QUERY, outputs.get("show configuration commands"))
        if not isinstance(config, str):
            return fail("Ethernet configuration evidence is unavailable.")
        static = set()
        for line in config.splitlines():
            if not line.strip():
                continue
            if not line.strip().startswith("set "):
                return fail("Invalid Ethernet configuration output.")
            if not line.strip().startswith("set interfaces ethernet "):
                continue
            parts = shlex.split(line)
            if parts[-2] == "address" and "/" in parts[-1] and ":" not in parts[-1]:
                static.add((tuple(parts[3:-2]), IPv4Interface(parts[-1])))
        if intent in LAN_REMOVALS:
            found = ((name,), address) in static
            if precheck and endpoint and str(address.ip) == endpoint[2]:
                return fail("Cannot remove the active SSH management address.")
            if precheck and not found:
                return fail(f"No static address {label} to remove.")
            if not precheck and (found or address in rows[name]):
                return fail(f"{label} is still present.")
            return {"passed": True, "message": f"{label} " + ("can be removed." if precheck else "is absent."),
                    "details": {"checked_values": [label], "matched_values": [label] if precheck else [],
                                "expected_post_state": "address absent"}}

        if not interface_admin_state(state, {"interface": name}, disabled=False)["passed"]:
            return fail(f"Could not confirm that {name} is enabled.")
        if network.prefixlen < 31 and address.ip in (network.network_address, network.broadcast_address):
            return fail(f"{address} is not a usable interface address.")
        assigned = {ip for values in rows.values() for ip in values} | {ip for _, ip in static}
        for existing in assigned:
            if network.overlaps(existing.network):
                return fail(f"{network} overlaps existing interface address {existing}.")
        return {"passed": True, "message": f"No interface subnet conflict for {label}."}
    except (ValueError, KeyError, TypeError):
        return fail("Invalid interface address or incomplete router evidence.")


def interface_admin_state(state, parameters, *, disabled):
    name = parameters.get("interface") or parameters.get("interface_name")
    outputs = state.get("raw_command_outputs") or {}
    if not name:
        return {"passed": False, "message": "Missing physical interface name."}
    prefix = f"set interfaces ethernet {name} "
    config = [line.strip() for line in (outputs.get("show configuration commands") or "").splitlines()
              if line.strip().startswith(prefix)]
    row = _find_interface_line(outputs.get("show interfaces") or "", name)
    # VyOS S/L reports administrative state first and link state second.
    status = re.search(r"\s([AudD])/[AudD](?:\s|$)", row)
    flag = prefix + "disable" in config
    if status and config and flag != (status[1] == "A"):
        return {"passed": False, "message": f"Conflicting administrative state for {name}."}
    if not config and not status:
        return {"passed": False, "message": f"Could not confirm the administrative state of {name}."}
    actual = "disabled" if flag or (status and status[1] == "A") else "enabled"
    expected = "disabled" if disabled else "enabled"
    return {"passed": actual == expected, "message": f"{name} is administratively {actual}. Expected {expected}.",
            "details": {"checked_values": [name, expected], "matched_values": [name, actual],
                        "expected_post_state": expected}}


def _check_wan_dhcp(outputs, name, active, intent, endpoint, precheck):
    def fail(message):
        return {"passed": False, "message": message}

    raw = outputs.get(ETHERNET_QUERY, outputs.get("show configuration commands"))
    if not isinstance(raw, str) or (ETHERNET_QUERY not in outputs and not raw.strip()):
        return fail("Ethernet configuration is unavailable.")
    addresses = set()
    for line in raw.splitlines():
        if not line.strip():
            continue
        if not line.strip().startswith("set "):
            return fail("Invalid Ethernet configuration output.")
        if not line.strip().startswith("set interfaces ethernet "):
            if ETHERNET_QUERY in outputs:
                return fail("Unexpected Ethernet configuration output.")
            continue
        parts = shlex.split(line)
        if parts[3:5] == [name, "address"]:
            if len(parts) != 6:
                return fail(f"Incomplete address configuration on {name}.")
            addresses.add(parts[5])

    configured = "dhcp" in addresses
    adding = intent == "configure_wan_dhcp"
    if precheck and adding and not configured and (active or any(
        value not in ("dhcp", "dhcpv6") and ":" not in value for value in addresses
    )):
        return fail(f"{name} already has IPv4 addressing. Review it before enabling DHCP.")
    if precheck and not adding and endpoint and any(str(ip.ip) == endpoint[2] for ip in active):
        return fail(f"Cannot remove DHCP from {name} while it carries the SSH management connection.")

    expected = adding != precheck
    actual = "configured" if configured else "absent"
    message = f"IPv4 DHCP client on {name} is {actual}."
    if configured != expected:
        return fail(message + (" Expected DHCP to be configured." if expected else " Expected DHCP to be absent."))
    if adding and not precheck and not active:
        message += " No IPv4 address is visible yet."
    return {"passed": True, "message": message,
            "details": {"checked_values": [name, "address dhcp"],
                        "matched_values": [name, "address dhcp"] if configured else [name],
                        "active_ipv4": sorted(map(str, active)),
                        "expected_pre_state" if precheck else "expected_post_state": actual}}


def _find_interface_line(raw_text: str, interface: str) -> str:
    prefix = str(interface).lower()
    for line in raw_text.splitlines():
        stripped = line.strip()
        if stripped == prefix or stripped.startswith(prefix + " "):
            return stripped
    return ""
