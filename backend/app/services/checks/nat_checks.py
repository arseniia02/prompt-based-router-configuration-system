def _raw_text(state: dict) -> str:
    return "\n".join(str(value) for value in (state.get("raw_command_outputs") or {}).values()).lower()


def _rule_id(parameters: dict) -> str:
    return str(parameters.get("rule_id") or parameters.get("nat_rule_id") or "").strip()


def _rule_matches(rule: dict, rule_id: str) -> bool:
    return str(rule.get("rule_id") or rule.get("nat_rule_id") or "").strip() == rule_id


def _rule_value(rule: dict, *keys: str) -> str:
    for key in keys:
        value = rule.get(key)
        if value not in (None, ""):
            return str(value).strip().lower()
    return ""


def nat_rule_absent(state: dict, parameters: dict) -> dict:
    rule_id = _rule_id(parameters)
    rules = state.get("nat_data", {}).get("rules", [])
    exists = any(_rule_matches(rule, rule_id) for rule in rules if isinstance(rule, dict))
    exists = exists or bool(rule_id and f"rule {rule_id}" in _raw_text(state))
    return {"passed": not exists, "message": "NAT rule slot is available." if not exists else "NAT rule already exists."}


def nat_rule_present(state: dict, parameters: dict) -> dict:
    rule_id = _rule_id(parameters)
    rules = state.get("nat_data", {}).get("rules", [])
    exists = any(_rule_matches(rule, rule_id) for rule in rules if isinstance(rule, dict))
    exists = exists or bool(rule_id and f"rule {rule_id}" in _raw_text(state))
    return {"passed": exists, "message": "Expected NAT rule is present." if exists else "Expected NAT rule is missing."}


def nat_source_masquerade_non_conflicting(state: dict, parameters: dict) -> dict:
    rule_id = _rule_id(parameters)
    source_cidr = str(parameters.get("source_cidr") or "").strip().lower()
    wan_interface = str(parameters.get("wan_interface") or parameters.get("outbound_interface") or "").strip().lower()
    rules = state.get("nat_data", {}).get("rules", [])
    raw = _raw_text(state)

    matching_rule = None
    for rule in rules if isinstance(rules, list) else []:
        if isinstance(rule, dict) and _rule_matches(rule, rule_id):
            matching_rule = rule
            break

    if matching_rule:
        existing_source = _rule_value(matching_rule, "source_cidr", "source_address", "source")
        existing_wan = _rule_value(matching_rule, "outbound_interface", "wan_interface", "outbound-interface")
        same_source = bool(source_cidr and source_cidr == existing_source)
        same_wan = bool(wan_interface and wan_interface == existing_wan)
        if same_source and same_wan:
            return {
                "passed": False,
                "message": f"NAT rule {rule_id} already exists for source {source_cidr} through {wan_interface}.",
                "details": {
                    "requested_nat_rule_id": rule_id,
                    "requested_source_cidr": source_cidr,
                    "requested_wan_interface": wan_interface,
                    "matched_existing_rule": matching_rule,
                    "conflict_reason": "same_rule_id_same_source_and_wan",
                },
            }
        return {
            "passed": False,
            "message": (
                f"NAT rule ID {rule_id} is already used by a different NAT rule. "
                "Choose a different NAT rule ID or update the existing rule intentionally."
            ),
            "details": {
                "requested_nat_rule_id": rule_id,
                "requested_source_cidr": source_cidr,
                "requested_wan_interface": wan_interface,
                "matched_existing_rule": matching_rule,
                "conflict_reason": "same_rule_id_different_nat_object",
            },
        }

    same_raw_object = (
        bool(rule_id and f"rule {rule_id}" in raw)
        and bool(source_cidr and source_cidr in raw)
        and bool(wan_interface and wan_interface in raw)
    )
    if same_raw_object:
        return {
            "passed": False,
            "message": f"Collected router output already contains NAT rule {rule_id} for {source_cidr} through {wan_interface}.",
            "details": {
                "requested_nat_rule_id": rule_id,
                "requested_source_cidr": source_cidr,
                "requested_wan_interface": wan_interface,
                "conflict_reason": "raw_output_contains_same_nat_object",
            },
        }

    return {
        "passed": True,
        "message": (
            f"No existing NAT source masquerade rule was found with rule ID {rule_id}, "
            f"source {source_cidr or 'not specified'}, and WAN interface {wan_interface or 'not specified'}."
        ),
        "details": {
            "requested_nat_rule_id": rule_id,
            "requested_source_cidr": source_cidr,
            "requested_wan_interface": wan_interface,
            "conflict_reason": None,
        },
    }


def nat_multiple_networks_non_conflicting(state: dict, parameters: dict) -> dict:
    networks = parameters.get("nat_networks") or []
    if not isinstance(networks, list):
        return {
            "passed": False,
            "message": "NAT multiple-network request did not contain a valid nat_networks list.",
            "details": {"requested_nat_networks": networks},
        }

    conflicts = []
    checked = []
    for item in networks:
        if not isinstance(item, dict):
            continue
        result = nat_source_masquerade_non_conflicting(state, {**parameters, **item})
        checked.append(result.get("details", {}))
        if not result.get("passed"):
            conflicts.append(result.get("message") or "NAT network conflicts with existing state.")

    if conflicts:
        return {
            "passed": False,
            "message": "One or more requested NAT network rules conflict with existing router state: " + "; ".join(conflicts),
            "details": {"checked_networks": checked, "conflicts": conflicts},
        }

    return {
        "passed": True,
        "message": "No requested NAT network rule duplicates an existing source, WAN interface, and rule ID combination.",
        "details": {"checked_networks": checked},
    }


def nat_rule_exists_before_delete(state: dict, parameters: dict) -> dict:
    result = nat_rule_present(state, parameters)
    return {
        "passed": result.get("passed"),
        "message": "NAT rule exists and can be deleted." if result.get("passed") else "NAT rule is missing; delete cannot proceed.",
    }
