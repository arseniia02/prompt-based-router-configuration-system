import shlex
from ipaddress import ip_address


DNS_QUERY = 'show configuration commands | match "set system name-server"'
DNS_INTENTS = {
    "set_dns_servers", "remove_dns_server",
    "delete_set_dns_servers_configuration", "delete_remove_dns_server_configuration",
}


def _address(value):
    if not isinstance(value, str) or "%" in value:
        raise ValueError
    return str(ip_address(value))


def check_dns(state, parameters, intent_type, *, precheck):
    adding = intent_type == "set_dns_servers"
    servers = parameters.get("dns_servers") if adding else [parameters.get("dns_server")]
    try:
        if not isinstance(servers, list) or not servers:
            raise ValueError
        requested = [_address(value) for value in servers]
        if not adding and "dns_servers" in parameters and parameters["dns_servers"] != servers:
            return {"passed": False, "message": "Specify one DNS server per removal request."}
    except ValueError:
        return {"passed": False, "message": "Provide valid DNS server IP addresses."}
    if len(set(requested)) != len(requested):
        return {"passed": False, "message": "Specify each DNS server only once."}

    outputs = state.get("raw_command_outputs") or {}
    # An empty successful filter means no servers. Missing output is inconclusive.
    raw = outputs.get(DNS_QUERY)
    if not isinstance(raw, str):
        return {"passed": False, "message": "System DNS configuration is unavailable."}
    configured = set()
    try:
        for line in raw.splitlines():
            parts = shlex.split(line)
            if not parts:
                continue
            if len(parts) != 4 or parts[:3] != ["set", "system", "name-server"]:
                raise ValueError
            configured.add(_address(parts[3]))
    except ValueError:
        return {"passed": False, "message": "Could not verify the system DNS configuration output."}

    expect_present = adding != precheck
    found = [ip for ip in requested if ip in configured]
    mismatch = [ip for ip in requested if (ip in configured) != expect_present]
    expected = "present" if expect_present else "absent"
    message = f"System DNS servers confirmed {expected}: {', '.join(requested)}."
    if mismatch:
        reason = "missing" if expect_present else "already configured" if precheck else "still configured"
        message = f"System DNS servers {reason}: {', '.join(mismatch)}."
    return {"passed": not mismatch, "message": message,
            "details": {"checked_values": requested, "matched_values": found,
                        "expected_pre_state" if precheck else "expected_post_state": expected}}
