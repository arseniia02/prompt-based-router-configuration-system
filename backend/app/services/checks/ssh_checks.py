import re
import shlex
from ipaddress import IPv4Interface

from .firewall_checks import FIREWALL_QUERY, _ssh_allowed, firewall_chain


SSH_QUERY = 'show configuration commands | match "service ssh"'
SSH_REMOVALS = {"disable_ssh_service", "delete_enable_ssh_service_configuration",
                "delete_disable_ssh_service_configuration", "delete_change_ssh_port_configuration"}
MANAGEMENT_DELETE = "delete_configure_management_interface_configuration"
SSH_CHANGES = {"enable_ssh_service", "change_ssh_port", "configure_management_interface"}
MANAGEMENT_INTENTS = SSH_REMOVALS | SSH_CHANGES | {MANAGEMENT_DELETE}


def _management_address(outputs, name, address, deleting, precheck, endpoint):
    interface_lines = outputs["show interfaces"].splitlines()
    lines = iter(interface_lines)
    row = next((line.split() for line in lines if line.split()[:1] == [name]), None)
    if not row:
        return "The selected management interface was not found."
    if not deleting and any(s.startswith("A/") for s in row):
        return "The management interface is administratively disabled."
    addresses = row[1:2]
    for line in lines:
        fields = line.split()
        if len(fields) != 1 or "/" not in fields[0]:
            break
        addresses.extend(fields)
    if not precheck and not deleting:
        if str(address) not in addresses:
            return f"Could not confirm {address} on {name}."
        return None

    if not deleting:
        for line in interface_lines:
            fields = line.split()
            if not fields:
                continue
            value = fields[1] if len(fields) > 1 else fields[0]
            if re.fullmatch(r"[0-9.]+/\d+", value) and IPv4Interface(value).network.overlaps(address.network):
                return f"Management address overlaps the active address {value}."

    raw = outputs["show configuration commands"]
    if not raw.strip() or any(not line.strip().startswith("set ") for line in raw.splitlines() if line.strip()):
        return "Management address configuration is unavailable."
    found = False
    for line in raw.splitlines():
        if not line.startswith("set interfaces "):
            continue
        parts = shlex.split(line)
        if len(parts) < 6 or parts[-2] != "address" or "/" not in parts[-1] or ":" in parts[-1]:
            continue
        existing = IPv4Interface(parts[-1])
        if parts[2:4] == ["ethernet", name] and len(parts) == 6 and existing == address:
            found = True
        elif not deleting and existing.network.overlaps(address.network):
            return f"Management address overlaps {existing}."
    if deleting:
        if precheck and (not endpoint or not endpoint[2] or str(address.ip) == endpoint[2]):
            return "Cannot remove the active SSH management address."
        if found != precheck or (not precheck and str(address) in addresses):
            return f"{address} is {'still configured' if not precheck else 'not configured'} on {name}."
    elif found or str(address) in addresses:
        return f"{address} is already configured on {name}."
    return None


def check_management(state, parameters, intent, endpoint, *, precheck):
    outputs = state.get("raw_command_outputs") or {}
    def fail(message):
        return {"passed": False, "message": message}

    try:
        target = []
        if intent in ("configure_management_interface", MANAGEMENT_DELETE):
            name = parameters["management_interface"]
            address = IPv4Interface(parameters["management_ip_cidr"])
            error = _management_address(outputs, name, address, intent == MANAGEMENT_DELETE, precheck, endpoint)
            if error:
                return fail(error)
            target = [name, str(address)]
            if intent == MANAGEMENT_DELETE:
                return {"passed": True, "message": f"{address} on {name} " + ("can be removed." if precheck else "is absent."),
                        "details": {"checked_values": target, "expected_post_state": "address absent"}}

        absent = ssh_service_state(state, parameters, present=False)
        if "details" not in absent:
            return absent
        if intent in SSH_REMOVALS:
            if not precheck:
                return absent
            if absent["passed"]:
                return fail("SSH is already absent.")
            return fail("Removing SSH would disable the application's management connection.")

        port = int(str(parameters["ssh_port"]))
        if not 1 <= port <= 65535:
            return fail("SSH port must be between 1 and 65535.")
        present = ssh_service_state(state, parameters, present=True)
        if precheck and intent == "enable_ssh_service" and not absent["passed"]:
            return fail("SSH is already configured. Use the SSH port change operation.")
        if precheck and intent == "change_ssh_port":
            if absent["passed"]:
                return fail("SSH is not configured.")
            if present["passed"] or (endpoint and port == endpoint[1]):
                return fail(f"SSH already uses port {port}.")
        if not precheck and not present["passed"]:
            return present

        rules, actions = firewall_chain(outputs[FIREWALL_QUERY], "input")
        destination = str(address.ip) if target else endpoint[2]
        if (rules or actions) and not _ssh_allowed(rules, actions, (endpoint[0], port, destination)):
            return fail(f"Cannot confirm firewall access to SSH port {port} from the management source.")
        listeners = re.findall(r"^set service ssh listen-address ['\"]?([^'\s\"]+)", outputs[SSH_QUERY], re.M)
        if listeners and destination not in listeners and "0.0.0.0" not in listeners:
            return fail(f"SSH is not configured to listen on {destination}.")
    except (KeyError, ValueError, TypeError, IndexError, AttributeError):
        return fail("Missing or invalid SSH, firewall or management address evidence.")
    target.append(f"SSH port {port}")
    return {"passed": True, "message": ("Pre-check passed for " if precheck else "Verified ") + ", ".join(target) + ".",
            "details": {"checked_values": target, "matched_values": [] if precheck else target,
                        "expected_post_state": "management access configured"}}


def ssh_service_state(state, parameters, *, present):
    outputs = state.get("raw_command_outputs") or {}
    output = outputs.get(SSH_QUERY)
    if not isinstance(output, str):
        return {"passed": False, "message": "SSH configuration output is unavailable."}
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    if any(not line.startswith("set ") for line in lines):
        return {"passed": False, "message": "Could not interpret SSH configuration output."}
    ssh = [line for line in lines if line.split()[:3] == ["set", "service", "ssh"]]
    ports = re.findall(r"^set service ssh port ['\"]?(\d+)['\"]?$", "\n".join(ssh), re.M)
    port = str(parameters.get("ssh_port") or "")
    expected = f"SSH on port {port}" if present else "SSH absent"
    actual = ("SSH on port " + ", ".join(ports) if ports else "SSH configured") if ssh else "SSH absent"
    return {"passed": port in ports if present else not ssh,
            "message": f"Expected {expected}. Found {actual}.",
            "details": {"checked_values": [expected], "matched_values": [actual],
                        "expected_post_state": expected}}
