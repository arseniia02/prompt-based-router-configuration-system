def _raw_text(state: dict) -> str:
    return "\n".join(str(value) for value in (state.get("raw_command_outputs") or {}).values()).lower()


def firewall_rule_absent(state: dict, parameters: dict) -> dict:
    rule_id = str(parameters.get("rule_id") or parameters.get("rule_number"))
    rules = state.get("access_control_data", {}).get("rules", [])
    exists = any(str(rule.get("rule_id") or rule.get("rule_number")) == rule_id for rule in rules if isinstance(rule, dict))
    exists = exists or bool(rule_id and f"rule {rule_id}" in _raw_text(state))
    return {"passed": not exists, "message": "Firewall rule slot is available." if not exists else "Firewall rule already exists."}


def firewall_rule_present(state: dict, parameters: dict) -> dict:
    rule_id = str(parameters.get("rule_id") or parameters.get("rule_number"))
    rules = state.get("access_control_data", {}).get("rules", [])
    exists = any(str(rule.get("rule_id") or rule.get("rule_number")) == rule_id for rule in rules if isinstance(rule, dict))
    exists = exists or bool(rule_id and f"rule {rule_id}" in _raw_text(state))
    return {"passed": exists, "message": "Expected firewall rule is present." if exists else "Expected firewall rule is missing."}


def firewall_rule_exists_before_delete(state: dict, parameters: dict) -> dict:
    result = firewall_rule_present(state, parameters)
    return {
        "passed": result.get("passed"),
        "message": "Firewall rule exists and can be deleted." if result.get("passed") else "Firewall rule is missing; delete cannot proceed.",
    }
