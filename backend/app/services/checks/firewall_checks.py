import shlex
from ipaddress import ip_address, ip_network


FIREWALL_QUERY = 'show configuration commands | match "firewall ipv4"'


def is_firewall_change(commands):
    return any(cmd.startswith(("set firewall ipv4 ", "delete firewall ipv4 ")) for cmd in commands)


def _covers(rule, packet):
    """Compare the match fields used by the application's IPv4 templates."""
    for field in rule:
        if field[0] in ("action", "description", "log", "counter"):
            continue
        if field in packet:
            continue
        if field[:2] in (("source", "address"), ("destination", "address")):
            other = next((f for f in packet if f[:2] == field[:2]), None)
            if other and ip_network(other[2], strict=False).subnet_of(ip_network(field[2], strict=False)):
                continue
        return False
    return True


def _input_default(output):
    """Read only the operational IPv4 input chain, never forward or output."""
    in_input = False
    for line in (output or "").splitlines():
        line = line.strip().lower()
        if ' firewall "' in line:
            in_input = line == 'ipv4 firewall "input filter"'
        elif in_input and line.split()[:3] == ["default", "accept", "all"]:
            return {("accept",)}
    return set()


def _ssh_allowed(rules, default, endpoint):
    if not endpoint or not endpoint[0]:
        return False
    source, port, destination = endpoint
    packet = {("protocol", "tcp"), ("destination", "port", str(port)), ("state", "new"),
              ("source", "address", str(ip_address(source))), ("destination", "address", destination)}
    for number in sorted(rules):
        rule = rules[number]
        states = {f for f in rule if f[0] == "state"}
        if ("disable",) in rule or (states and ("state", "new") not in states):
            continue
        if _covers(rule - states, packet):
            return ("action", "accept") in rule
        # An unsupported deny condition cannot be assumed to spare management traffic.
        if ("action", "accept") not in rule and any(
            f[0] not in ("action", "protocol", "source", "destination", "description", "log", "counter", "state")
            or (f[:2] == ("destination", "port") and not f[-1].isdigit())
            for f in rule
        ):
            return False
    return ("accept",) in default


def firewall_chain(raw, chain):
    rules, actions = {}, set()
    for line in raw.splitlines():
        if not line.strip():
            continue
        parts = tuple(shlex.split(line))
        if not parts or parts[0] != "set":
            raise ValueError("Invalid firewall output")
        if parts[:5] != ("set", "firewall", "ipv4", chain, "filter"):
            continue
        if parts[5:6] == ("default-action",):
            actions.add((parts[6],))
        elif parts[5:6] == ("rule",):
            if len(parts) < 8:
                raise ValueError("Incomplete firewall rule")
            rules.setdefault(int(parts[6]), set()).add(parts[7:])
    return rules, actions


def check_firewall(state, commands, intent, *, precheck, endpoint):
    """Match one rendered firewall operation against its exact chain and rule."""
    def fail(reason):
        return {"passed": False, "message": reason}

    raw = (state.get("raw_command_outputs") or {}).get(FIREWALL_QUERY)
    if not isinstance(raw, str):
        return fail("Firewall configuration output is unavailable.")
    try:
        changes = [tuple(shlex.split(c)) for c in commands if c.startswith(("set firewall ipv4 ", "delete firewall ipv4 "))]
        first = changes[0]
        chain = first[3]
        deleting = first[0] == "delete"
        default = first[5] == "default-action"
        number = None if default else int(first[6])
        prefix = first[:6 if default else 7]
        if (chain not in ("input", "forward", "output") or first[4] != "filter"
                or first[5] not in ("rule", "default-action")
                or any(c[:len(prefix)] != prefix for c in changes)):
            return fail("Invalid or inconsistent firewall target.")
        expected = {c[len(prefix):] for c in changes} if not deleting else set()
        label = f"{chain} default action" if default else f"{chain} rule {number}"
        rules, actions = firewall_chain(raw, chain)
        current = actions if default else rules.get(number, set())
        editing = intent in ("change_firewall_rule_action", "change_firewall_rule_port")
        if precheck:
            if (editing or deleting) and not current:
                return fail(f"{label} does not exist.")
            if not (default or editing or deleting) and current:
                return fail(f"{label} is already in use.")
            if expected and expected <= current:
                return fail(f"{label} already has the requested settings.")
            if default:
                actions = expected
            elif deleting:
                del rules[number]
            else:
                retained = {f for f in current if not any(f[:-1] == e[:-1] for e in expected)}
                rules[number] = retained | expected
        elif deleting and current:
            return fail(f"{label} is still configured.")
        elif not deleting and not expected <= current:
            missing = ", ".join(" ".join(f) for f in sorted(expected - current))
            return fail(f"{label} is missing: {missing}.")

        if not default and not deleting:
            target = rules[number]
            if ("disable",) in target:
                return fail(f"{label} is disabled.")
            for other, rule in rules.items():
                if other == number or ("disable",) in rule:
                    continue
                if other < number and _covers(rule, target):
                    return fail(f"{label} is shadowed by earlier rule {other}.")
                if precheck and not editing and _covers(rule, target) and _covers(target, rule):
                    return fail(f"{label} duplicates the match conditions of rule {other}.")
        if chain == "input" and (default or deleting or editing or intent == "block_ssh_from_untrusted"):
            outputs = state["raw_command_outputs"]
            if not actions and not default:
                actions = _input_default(outputs.get("show firewall"))
            # Post-collection opened a new SSH session. Some deletion policies
            # collect only configuration lines, which omit the implicit default.
            reconnected = (not precheck and deleting and not default and not rules and not actions
                           and "show firewall" not in outputs and endpoint and endpoint[0])
            if not reconnected and not _ssh_allowed(rules, actions, endpoint):
                return fail("Cannot confirm SSH management access under the requested input policy.")
    except (ValueError, IndexError, TypeError):
        return fail("Could not verify firewall fields or management access from the collected configuration.")

    evidence = [label] + [" ".join(f) for f in sorted(expected)]
    return {"passed": True, "message": f"Pre-check passed for {label}." if precheck else f"Verified {label}.",
            "details": {"checked_values": evidence, "matched_values": [] if deleting else evidence,
                        "expected_post_state": "absent" if deleting else "configured"}}
