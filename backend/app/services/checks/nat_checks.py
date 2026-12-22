import shlex
from ipaddress import IPv4Network


NAT_QUERY = 'show configuration commands | match "nat source"'
NAT_ADDITIONS = {"add_source_nat_masquerade", "add_nat_for_multiple_networks"}
NAT_INTENTS = NAT_ADDITIONS | {
    "remove_source_nat_rule", "delete_remove_source_nat_rule_configuration",
    "delete_add_source_nat_masquerade_configuration", "delete_add_nat_for_multiple_networks_configuration",
}


def _rule_id(value):
    text = str(value)
    if not text.isascii() or not text.isdigit() or text.startswith("0"):
        raise ValueError("Provide a positive NAT rule number.")
    return text


def _source_rules(outputs):
    raw = outputs.get(NAT_QUERY)
    table = outputs.get("show nat source rules")
    if not isinstance(raw, str) or not isinstance(table, str) or not table.strip():
        raise ValueError("Source NAT configuration or rule table is unavailable.")
    rules, active = {}, {}
    for line in raw.splitlines():
        parts = shlex.split(line)
        if not parts:
            continue
        if parts[0] != "set":
            raise ValueError("Invalid source NAT configuration output.")
        if parts[:4] == ["set", "nat", "source", "rule"]:
            if len(parts) < 6:
                raise ValueError("Incomplete NAT rule configuration.")
            rules.setdefault(_rule_id(parts[4]), set()).add(tuple(parts[5:]))
    if table.strip().lower() != "nat is not configured":
        if not table.split()[:2] == ["Rule", "Source"]:
            raise ValueError("Unrecognized source NAT table.")
        for line in table.splitlines():
            fields = line.split()
            if fields and fields[0].isdigit():
                if len(fields) < 6:
                    raise ValueError("Incomplete source NAT table row.")
                active[fields[0]] = (fields[1], fields[4], fields[5])
    return rules, active


def _requested_rules(parameters, multiple):
    items = parameters.get("nat_networks") if multiple else [parameters]
    if not isinstance(items, list) or not items or (multiple and len(items) < 2):
        raise ValueError("Provide a separate rule ID and source network for each NAT rule.")
    wan = parameters.get("wan_interface")
    if not isinstance(wan, str) or not wan.strip():
        raise ValueError("The NAT outbound interface is missing.")
    requested = {}
    for item in items:
        if not isinstance(item, dict) or not item.get("source_cidr") or not item.get("nat_rule_id"):
            raise ValueError("Each NAT entry needs its own rule ID and source CIDR.")
        rid = _rule_id(item["nat_rule_id"])
        if item.get("wan_interface", wan) != wan:
            raise ValueError("All requested NAT rules must use the shared outbound interface.")
        net = IPv4Network(str(item["source_cidr"]))
        if rid in requested or any(net.overlaps(other) for other in requested.values()):
            raise ValueError(f"Duplicate rule ID or overlapping source network at NAT rule {rid}.")
        requested[rid] = net
    return requested


def check_nat(state, parameters, intent, *, precheck):
    outputs = state.get("raw_command_outputs") or {}
    try:
        rules, active = _source_rules(outputs)
        if intent not in NAT_ADDITIONS:
            key = "rule_number" if intent == "delete_add_nat_for_multiple_networks_configuration" else "nat_rule_id"
            rid = _rule_id(parameters.get(key))
            if parameters.get("nat_rule_ids") or parameters.get("nat_networks"):
                raise ValueError("Remove one source NAT rule per request.")
            if precheck and rid not in rules:
                raise ValueError(f"Source NAT rule {rid} is not configured.")
            if not precheck and (rid in rules or rid in active):
                raise ValueError(f"Source NAT rule {rid} is still present.")
            return {"passed": True, "message": f"Source NAT rule {rid} " + ("can be removed." if precheck else "is absent."),
                    "details": {"checked_values": [rid], "matched_values": [rid] if precheck else [],
                                "expected_post_state": "absent"}}

        multiple = intent == "add_nat_for_multiple_networks"
        requested = _requested_rules(parameters, multiple)
        wan = parameters["wan_interface"]
        if precheck and not any(line.split()[:1] == [wan] for line in (outputs.get("show interfaces") or "").splitlines()):
            raise ValueError(f"Outbound interface {wan} was not found.")
        for rid, net in requested.items():
            outbound = ("outbound-interface", "name", wan)
            if precheck:
                if rid in rules or rid in active:
                    raise ValueError(f"Source NAT rule {rid} is already in use.")
                for other, fields in rules.items():
                    if outbound not in fields:
                        continue
                    for field in fields:
                        if field[:2] == ("source", "address") and net.overlaps(IPv4Network(field[2])):
                            raise ValueError(f"{net} overlaps NAT rule {other} on {wan}.")
                continue
            fields = rules.get(rid, set())
            expected = {outbound, ("source", "address", str(net)), ("translation", "address", "masquerade")}
            if not multiple and parameters.get("nat_description"):
                expected.add(("description", parameters["nat_description"]))
            if not expected <= fields or active.get(rid) != (str(net), wan, "masquerade") or ("disable",) in fields:
                raise ValueError(f"Cannot confirm source NAT rule {rid} for {net} through {wan} with masquerade.")
    except (ValueError, IndexError, TypeError) as exc:
        return {"passed": False, "message": str(exc)}
    evidence = [f"Rule {rid}: {net} via {wan} (masquerade)" for rid, net in requested.items()]
    return {"passed": True, "message": ("Pre-check passed for " if precheck else "Verified ") + ", ".join(evidence),
            "details": {"checked_values": evidence, "matched_values": [] if precheck else evidence,
                        "expected_post_state": "source NAT rules present"}}
