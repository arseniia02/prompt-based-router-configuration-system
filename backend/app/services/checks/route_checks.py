import re
import shlex
from ipaddress import IPv4Address, IPv4Interface, IPv4Network
from .dns_checks import check_dns
from .interface_checks import ETHERNET_QUERY, _interface_addresses


ROUTE_QUERY = 'show configuration commands | match "protocols static route"'
WAN_REMOVE = "delete_configure_wan_static_configuration"
WAN_INTENTS = {"configure_wan_static", WAN_REMOVE}
ROUTE_INTENTS = WAN_INTENTS | {
    "add_static_route", "remove_static_route", "change_static_route_next_hop",
    "add_default_route", "remove_default_route", "delete_change_static_route_next_hop_configuration",
    "delete_add_static_route_configuration", "delete_remove_static_route_configuration",
    "delete_add_default_route_configuration", "delete_remove_default_route_configuration",
}


def _route_evidence(outputs, destination, interface=None):
    config = outputs.get(ROUTE_QUERY, outputs.get("show configuration commands"))
    table = outputs.get("show ip route")
    if not isinstance(config, str) or not isinstance(table, str) or not table.strip():
        raise ValueError
    if ROUTE_QUERY not in outputs and not config.strip():
        raise ValueError  # Only a successful filtered query can legitimately be empty.
    configured, hops, selected = False, set(), set()
    for line in config.splitlines():
        line = line.strip()
        if not line:
            continue
        if not line.startswith("set "):
            raise ValueError
        if not line.startswith("set protocols static route "):
            continue
        parts = shlex.split(line)
        if parts[4] != destination:
            continue
        configured = True
        if parts[5:6] == ["next-hop"]:
            hops.add(str(IPv4Address(parts[6])))

    # FRR can print additional equal-cost next hops on continuation lines.
    current = False
    valid = False
    for line in table.splitlines():
        row = re.match(r"^\s*([A-Z])([a-z>*]+)?\s+([0-9.]+/\d+)\s+", line)
        if row:
            valid = True
            current = row[1] == "S" and row[3] == destination and ">" in (row[2] or "")
        elif not re.match(r"^\s+\*?\s*(?:\[\d+/\d+\]\s+)?via ", line):
            current = False
        if current:
            via = re.search(r"\bvia\s+([0-9.]+)(?=,|\s|$)", line)
            if via and (interface is None or re.match(
                rf"[,\s]+{re.escape(interface)}(?:[,\s]|$)", line[via.end():]
            )):
                selected.add(str(IPv4Address(via[1])))
    if not valid:
        raise ValueError
    return configured, hops, selected


def check_route(state, parameters, intent, *, precheck):
    def fail(reason):
        return {"passed": False, "message": reason}

    default = "default_route" in intent
    adding = intent.startswith("add_")
    changing = intent == "change_static_route_next_hop"
    try:
        dest = "0.0.0.0/0" if default else parameters["destination_cidr"]
        if "/" not in dest or str(IPv4Network(dest)) != dest:
            return fail("Provide a valid IPv4 destination network in CIDR notation.")
        if not default and dest == "0.0.0.0/0":
            return fail("Use the default route operation for 0.0.0.0/0.")
        configured, hops, selected = _route_evidence(state.get("raw_command_outputs") or {}, dest)
        if adding or changing:
            key = "default_gateway" if default else "new_next_hop" if changing else "next_hop"
            new = str(IPv4Address(str(parameters[key])))
        if changing:
            old = str(IPv4Address(str(parameters["old_next_hop"])))
    except (ValueError, KeyError, TypeError, IndexError):
        return fail("Missing or invalid IPv4 route parameters or router evidence.")

    if precheck:
        if adding and configured:
            return fail(f"A static route for {dest} is already configured.")
        if not adding and not configured:
            return fail(f"No configured static route for {dest} was found.")
        if changing and old not in hops:
            return fail(f"{old} is not a configured next hop for {dest}.")
        if changing and new in hops:
            return fail(f"{dest} already uses {new}.")
        return {"passed": True, "message": f"Static route pre-check passed for {dest}."}

    if not adding and not changing:
        if configured:
            return fail(f"The static route for {dest} is still configured.")
        message = f"Confirmed removal of the static configuration for {dest}."
        if selected:
            message += f" A route remains active via {', '.join(sorted(selected))}."
        return {"passed": True, "message": message,
                "details": {"checked_values": [dest], "matched_values": [], "expected_post_state": "static configuration absent"}}
    if changing and (old in hops or old in selected):
        return fail(f"The previous next hop {old} is still present for {dest}.")
    if new not in hops or new not in selected:
        return fail(f"Could not confirm {dest} via {new} in both configuration and selected routes.")
    return {"passed": True, "message": f"Verified {dest} via {new}.",
            "details": {"checked_values": [dest, new], "matched_values": [dest, new],
                        "expected_post_state": "configured and selected"}}


def wan_removal_commands(parameters):
    return ["configure",
            f"delete interfaces ethernet {parameters['wan_interface']} address '{parameters['wan_ip_cidr']}'",
            f"delete protocols static route 0.0.0.0/0 next-hop '{parameters['isp_gateway']}'",
            "commit", "save", "exit"]


def check_wan(state, parameters, intent, *, precheck, endpoint=None):
    def fail(message):
        return {"passed": False, "message": message}

    removing = intent == WAN_REMOVE
    outputs = state.get("raw_command_outputs") or {}
    try:
        name = parameters["wan_interface"]
        address = IPv4Interface(parameters["wan_ip_cidr"])
        network = address.network
        if not re.fullmatch(r"eth[0-9]+", name) or str(address) != parameters["wan_ip_cidr"]:
            return fail("Provide a physical Ethernet interface and IPv4 address with prefix length.")
        rows = _interface_addresses(outputs["show interfaces"])
        if name not in rows:
            return fail(f"Could not confirm physical interface {name}.")
        configured, hops, selected = _route_evidence(
            outputs, "0.0.0.0/0", name if not precheck and not removing else None
        )
        addresses = set()
        for line in outputs[ETHERNET_QUERY].splitlines():
            parts = shlex.split(line)
            if not parts:
                continue
            if parts[:3] != ["set", "interfaces", "ethernet"]:
                raise ValueError
            if parts[3:5] == [name, "address"]:
                addresses.add(parts[5])
        gateway = parameters.get("isp_gateway") or parameters.get("default_gateway")
        if removing and precheck and not gateway:
            candidates = [hop for hop in hops if IPv4Address(hop) in network]
            if len(candidates) != 1:
                return fail(f"Specify one configured default gateway on {network}.")
            gateway = candidates[0]
        hop = IPv4Address(gateway)
        if str(hop) != gateway or hop not in network or hop == address.ip or (
            network.prefixlen < 31 and {hop, address.ip} & {network.network_address, network.broadcast_address}
        ):
            return fail(f"Provide distinct usable WAN and gateway addresses on {network}.")
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        return fail("Invalid WAN parameters or missing interface and routing evidence.")

    saved, active = str(address) in addresses, address in rows[name]
    if removing:
        if precheck:
            if endpoint and endpoint[2] == str(address.ip):
                return fail("Cannot remove the active SSH management address.")
            if not saved or not active or gateway not in hops:
                return fail(f"Cannot confirm {address} on {name} and static default gateway {gateway}.")
        elif saved or active or gateway in hops or gateway in selected:
            return fail(f"WAN address {address} or default gateway {gateway} is still present.")
    else:
        if precheck:
            if rows[name] or any(':' not in item and item != 'dhcpv6' for item in addresses):
                return fail(f"{name} already has IPv4 addressing or DHCP configured.")
            if configured or selected:
                return fail("A static default route already exists.")
            if any(network.overlaps(ip.network) for values in rows.values() for ip in values):
                return fail(f"{network} overlaps an existing interface subnet.")
        elif not (saved and active and gateway in hops and gateway in selected):
            return fail(f"Could not confirm {address} on {name} and a selected static default route via {gateway}.")
        if parameters.get("dns_servers") not in (None, []):
            dns = check_dns(state, parameters, "set_dns_servers", precheck=precheck)
            if not dns["passed"]:
                return dns

    expected = "present" if removing == precheck else "absent"
    values = [name, str(address), gateway]
    if not removing:
        values.extend(parameters.get("dns_servers") or [])
    return {"passed": True, "message": f"WAN check passed for {name}: {address} and default gateway {gateway}.",
            "details": {"isp_gateway": gateway, "checked_values": values,
                        "matched_values": values if expected == "present" else [name],
                        "expected_pre_state" if precheck else "expected_post_state": expected}}
