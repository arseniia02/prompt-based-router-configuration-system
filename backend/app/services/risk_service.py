RISK_ORDER = {"low": 1, "medium": 2, "high": 3, "critical": 4}


def calculate_risk(policy, validation_errors: list[str]) -> dict:
    base = (getattr(policy, "risk_base_level", None) or "").lower()
    if base not in RISK_ORDER:
        base = "critical"
    level = base
    if validation_errors and RISK_ORDER.get(base, 1) < RISK_ORDER["high"]:
        level = "high"
    factors = getattr(policy, "risk_factors", {}) or {}
    risk_reason = factors.get("risk_reason") if isinstance(factors, dict) else None
    risk_group = factors.get("risk_group") if isinstance(factors, dict) else None
    adjustment_rules = factors.get("runtime_adjustment_rules", []) if isinstance(factors, dict) else []

    summary = f"{level.title()} risk."
    if risk_reason:
        summary += f" {risk_reason}"
    elif risk_group:
        summary += f" This change belongs to the {str(risk_group).replace('_', ' ')} risk group."
    if factors:
        rules = "; ".join(str(rule) for rule in adjustment_rules[:2])
        if rules:
            summary += f" Risk may increase when: {rules}."
    if validation_errors:
        summary += " Validation issues must be resolved before deployment."
    return {
        "risk_base_level": level,
        "risk_summary": summary,
        "risk_reason": risk_reason,
        "risk_group": risk_group,
        "risk_adjustment_rules": adjustment_rules,
    }
