import shlex
from ipaddress import IPv4Address, IPv4Network


DHCP_QUERY = 'show configuration commands | match "dhcp-server"'
DHCP_DELETIONS = {
    "delete_change_dhcp_range_configuration": ("dhcp_network_name", "network_cidr"),
    "delete_remove_dhcp_subnet_configuration": ("dhcp_network_name", "network_cidr"),
    "delete_configure_lan_dhcp_server_configuration": ("dhcp_network_name", "lan_network_cidr"),
    "delete_configure_vlan_dhcp_server_configuration": ("vlan_dhcp_name", "vlan_network_cidr"),
}


def check_dhcp_deletion(state, parameters, intent, *, precheck):
    name_key, cidr_key = DHCP_DELETIONS[intent]
    name, cidr = parameters.get(name_key), parameters.get(cidr_key)
    target = {"dhcp_network_name": name, "network_cidr": cidr}
    output = (state.get("raw_command_outputs") or {}).get(DHCP_QUERY)
    try:
        if (not isinstance(name, str) or not name or not all(c.isalnum() or c in "_.-" for c in name)
                or not isinstance(cidr, str) or str(IPv4Network(cidr)) != cidr or not isinstance(output, str)):
            raise ValueError("Missing or invalid DHCP network, subnet or filtered configuration.")
        for line in output.splitlines():
            parts = shlex.split(line)
            if not parts:
                continue
            if parts[:3] != ["set", "service", "dhcp-server"]:
                raise ValueError("Unexpected DHCP configuration output.")
            if parts[3:4] == ["shared-network-name"] and (len(parts) < 5 or parts[5:] == ["subnet"]):
                raise ValueError("Incomplete DHCP shared network output.")
        if not precheck:
            return dhcp_subnet_removal(state, target, precheck=False)
        command, notice = dhcp_removal_plan(output, target)
        if notice:
            raise ValueError("This is the last subnet in the shared network. Use Remove DHCP subnet to review the wider deletion.")
        return {"passed": True, "message": f"This removes the entire DHCP subnet {cidr} from {name}, including all ranges.",
                "details": {"command": command, "expected_pre_state": "present"}}
    except ValueError as error:
        return {"passed": False, "message": str(error)}


def dhcp_removal_plan(output, parameters):
    """Choose the smallest valid deletion from the current DHCP configuration."""
    name = parameters.get("dhcp_network_name")
    if not isinstance(output, str) or not name or not all(c.isalnum() or c in "_.-" for c in name):
        raise ValueError("Missing DHCP evidence or invalid shared network name.")
    subnet = str(IPv4Network(parameters["network_cidr"]))
    networks = {}
    extra = set()
    for line in output.splitlines():
        if not line.strip():
            continue
        if not line.strip().startswith("set "):
            raise ValueError("Incomplete DHCP configuration output.")
        if not line.strip().startswith("set service dhcp-server"):
            continue
        parts = shlex.split(line)
        if parts[3:4] != ["shared-network-name"] or len(parts) < 5:
            extra.add(None)
            continue
        pool = parts[4]
        networks.setdefault(pool, set())
        if parts[5:6] == ["subnet"] and len(parts) >= 7:
            networks[pool].add(str(IPv4Network(parts[6])))
        else:
            extra.add(pool)
    if subnet not in networks.get(name, set()):
        raise ValueError("The requested DHCP subnet was not confirmed. Generate a new preview.")
    parent = f"delete service dhcp-server shared-network-name {name}"
    if len(networks[name]) > 1:
        return f"{parent} subnet {subnet}", ""
    if name in extra or (len(networks) == 1 and None in extra):
        raise ValueError("Additional DHCP settings would be lost. Review the parent configuration before removal.")
    if len(networks) > 1:
        return parent, f"This is the last subnet in {name}. The entire shared network {name} will be removed."
    return "delete service dhcp-server", (
        f"{name} contains the last DHCP subnet. This removes the entire IPv4 DHCP service on this router."
    )


def _subnet_settings(state, parameters):
    outputs = state.get("raw_command_outputs") or {}
    output = outputs.get(DHCP_QUERY, outputs.get("show configuration commands"))
    name = parameters.get("dhcp_network_name")
    if not name or not isinstance(output, str):
        raise ValueError("Missing DHCP network name or configuration output.")
    subnet = IPv4Network(parameters.get("network_cidr"))
    prefix = ["set", "service", "dhcp-server", "shared-network-name", name, "subnet"]
    settings = []
    for line in output.splitlines():
        line = line.strip()
        if not line:
            continue
        if not line.startswith("set "):
            raise ValueError("Unrecognized router configuration output.")
        if not line.startswith("set service dhcp-server "):
            continue
        parts = shlex.split(line)
        if parts[:6] == prefix:
            if len(parts) < 7:
                raise ValueError("Incomplete DHCP subnet configuration.")
            if IPv4Network(parts[6]) == subnet:
                settings.append(parts[7:])
    return f"{name} {subnet}", subnet, settings


def dhcp_subnet_removal(state, parameters, *, precheck):
    try:
        target, _, settings = _subnet_settings(state, parameters)
    except ValueError:
        return {"passed": False, "message": "Could not confirm DHCP subnet configuration."}
    actual = "present" if settings else "absent"
    expected = "present" if precheck else "absent"
    return {"passed": actual == expected, "message": f"DHCP subnet {target} is {actual}. Expected {expected}.",
            "details": {"checked_values": [target], "matched_values": [target] if settings else [],
                        "expected_post_state": "absent"}}


def dhcp_range_change(state, parameters, *, precheck):
    def reject(message):
        return {"passed": False, "message": message}

    try:
        target, subnet, settings = _subnet_settings(state, parameters)
        rid = str(parameters.get("range_id"))
        start = IPv4Address(parameters.get("dhcp_start_ip"))
        stop = IPv4Address(parameters.get("dhcp_stop_ip"))
        if not subnet.network_address < start <= stop < subnet.broadcast_address:
            return reject(f"Use an ordered range of usable addresses in {subnet}.")
        ranges = {}
        for item in settings:
            if item[:2] == ["option", "default-router"] and start <= IPv4Address(item[2]) <= stop:
                return reject(f"The DHCP range includes gateway {item[2]}.")
            if item[:1] == ["range"]:
                _, key, endpoint, address = item
                ranges.setdefault(key, {})[endpoint] = IPv4Address(address)
        if rid not in ranges:
            return reject(f"Could not find range {rid} under DHCP subnet {target}.")
        for key, bounds in ranges.items():
            low, high = bounds["start"], bounds["stop"]
            if key != rid and start <= high and low <= stop:
                return reject(f"The requested addresses overlap DHCP range {key} in {target}.")
    except (ValueError, KeyError, IndexError):
        return reject("Invalid range parameters or incomplete DHCP configuration evidence.")

    current = ranges[rid]
    matches = (current["start"], current["stop"]) == (start, stop)
    label = f"{target} range {rid}"
    if precheck:
        return {"passed": not matches, "message": f"{label} already has these addresses." if matches
                else f"{label} can be updated."}
    actual = f"{current['start']}â€“{current['stop']}"
    return {"passed": matches, "message": f"{label} is {actual}. Expected {start}â€“{stop}.",
            "details": {"checked_values": [label, str(start), str(stop)],
                        "matched_values": [label, str(current["start"]), str(current["stop"])],
                        "expected_post_state": "updated DHCP range"}}


def dhcp_configuration_present(state: dict, parameters: dict, *, domain: str) -> dict:
    output = (state.get("raw_command_outputs") or {}).get(DHCP_QUERY)
    if not isinstance(output, str):
        return {"passed": False, "message": "DHCP verification output is unavailable."}

    name = "vlan_dhcp_name" if domain == "vlan" else "dhcp_network_name"
    subnet = f"{domain}_network_cidr"
    gateway = f"{domain}_gateway_ip"
    fields = [name, subnet, "subnet_id", gateway, "dns_server", "range_id", "dhcp_start_ip", "dhcp_stop_ip"]
    if any(parameters.get(key) in (None, "") for key in fields):
        return {"passed": False, "message": "Missing expected DHCP parameters."}
    p = {key: str(parameters[key]) for key in fields}
    prefix = ("set", "service", "dhcp-server", "shared-network-name", p[name], "subnet", p[subnet])
    expected = [
        ("subnet-id", p["subnet_id"]),
        ("option", "default-router", p[gateway]),
        ("option", "name-server", p["dns_server"]),
        ("range", p["range_id"], "start", p["dhcp_start_ip"]),
        ("range", p["range_id"], "stop", p["dhcp_stop_ip"]),
    ]
    try:
        commands = {tuple(shlex.split(line)) for line in output.splitlines()}
    except ValueError:
        return {"passed": False, "message": "Could not parse DHCP verification output."}
    matched = [" ".join(item) for item in expected if prefix + item in commands]
    missing = [" ".join(item) for item in expected if prefix + item not in commands]
    target = f"DHCP network {p[name]} ({p[subnet]})"
    return {
        "passed": not missing,
        "message": f"{target} is missing: {', '.join(missing)}." if missing else f"Verified {target} and its address range.",
        "details": {"checked_values": [" ".join(item) for item in expected], "matched_values": matched,
                    "expected_post_state": target, "missing": missing},
    }


def dhcp_subnet_available(state: dict, parameters: dict, *, domain: str) -> dict:
    def reject(message):
        return {"passed": False, "message": message}

    try:
        subnet = IPv4Network(parameters.get(f"{domain}_network_cidr"))
        gateway = IPv4Address(parameters.get(f"{domain}_gateway_ip"))
        start = IPv4Address(parameters.get("dhcp_start_ip"))
        stop = IPv4Address(parameters.get("dhcp_stop_ip"))
        subnet_id = int(parameters.get("subnet_id"))
    except (ValueError, TypeError):
        return reject("Provide a valid DHCP subnet, subnet ID, gateway and address range.")
    if not subnet.network_address < gateway < subnet.broadcast_address:
        return reject(f"The gateway must be a usable address in {subnet}.")
    if not subnet.network_address < start <= stop < subnet.broadcast_address:
        return reject(f"The DHCP range must be ordered and contain only usable addresses in {subnet}.")
    if start <= gateway <= stop:
        return reject(f"The DHCP range includes the gateway {gateway}.")

    # Interface addresses identify the served network, not an existing DHCP pool.
    output = (state.get("raw_command_outputs") or {}).get(DHCP_QUERY)
    if not isinstance(output, str):
        return reject("DHCP configuration was not collected. Retry the state check.")
    try:
        for line in output.splitlines():
            parts = shlex.split(line)
            if not parts:
                continue
            if parts[0] != "set":
                return reject("Could not verify the DHCP configuration output.")
            if parts[:4] != ["set", "service", "dhcp-server", "shared-network-name"]:
                continue
            if parts[5:6] != ["subnet"]:
                continue
            existing = IPv4Network(parts[6])
            # Every valid existing pool range is contained in its configured subnet.
            if subnet.overlaps(existing):
                return reject(f"Requested subnet {subnet} overlaps DHCP subnet {existing} in {parts[4]}.")
            if parts[7:8] == ["subnet-id"] and int(parts[8]) == subnet_id:
                return reject(f"DHCP subnet ID {subnet_id} is already assigned to {existing}.")
    except (ValueError, IndexError):
        return reject("Could not read an existing DHCP subnet or subnet ID.")
    return {"passed": True, "message": f"No DHCP subnet or range conflict found for {subnet}."}
