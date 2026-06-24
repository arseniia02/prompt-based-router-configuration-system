import re
from typing import Any


DELETE_WORDS = ("delete_", "remove_", "_absent", "disable_", "disabled", "missing")
PRESENT_WORDS = ("present", "changed", "updated", "enabled", "exists", "allows", "accept", "drop", "block")


def run_generic_logic(logic_type: str, state: dict, parameters: dict) -> dict:
    raw_text = _state_text(state)
    identifiers = _important_parameter_values(parameters)
    evidence = _matching_values(raw_text, identifiers)
    expects_absent = _expects_absent(logic_type)
    expects_present = _expects_present(logic_type)

    if expects_absent:
        passed = not evidence
        return {
            "passed": passed,
            "message": (
                f"Generic delete/absence check passed for {logic_type}; no rendered object identifiers were found in collected router output."
                if passed
                else f"Generic delete/absence check failed for {logic_type}; collected router output still contains {', '.join(evidence)}."
            ),
            "details": {
                "logic_type": logic_type,
                "expected_state": "absent",
                "checked_values": identifiers,
                "matched_values": evidence,
            },
        }

    if expects_present:
        passed = _has_sufficient_evidence(identifiers, evidence)
        return {
            "passed": passed,
            "message": (
                f"Generic presence check passed for {logic_type}; collected router output contains the rendered object identifiers."
                if passed
                else f"Generic presence check failed for {logic_type}; collected router output did not contain enough rendered object identifiers."
            ),
            "details": {
                "logic_type": logic_type,
                "expected_state": "present",
                "checked_values": identifiers,
                "matched_values": evidence,
            },
        }

    return {
        "passed": True,
        "message": f"Generic metadata check accepted {logic_type}; no stricter backend rule was required.",
        "details": {
            "logic_type": logic_type,
            "expected_state": "metadata_only",
            "checked_values": identifiers,
            "matched_values": evidence,
        },
    }


def run_generic_pre_generation(logic_type: str, state: dict, parameters: dict, intent_type: str | None = None) -> dict:
    raw_text = _state_text(state)
    identifiers = _important_parameter_values(parameters)
    evidence = _matching_values(raw_text, identifiers)
    is_delete = _is_delete_intent(intent_type) or "before_delete" in logic_type or "missing" in logic_type

    if is_delete:
        passed = _has_sufficient_evidence(identifiers, evidence)
        return {
            "passed": passed,
            "message": (
                f"Pre-generation delete check passed for {logic_type}; the object appears to exist and can be removed."
                if passed
                else f"Pre-generation delete check failed for {logic_type}; the object was not found in collected router output."
            ),
            "details": {
                "logic_type": logic_type,
                "intent_type": intent_type,
                "expected_pre_state": "present_before_delete",
                "checked_values": identifiers,
                "matched_values": evidence,
            },
        }

    passed = not _has_sufficient_evidence(identifiers, evidence)
    return {
        "passed": passed,
        "message": (
            f"Pre-generation add/update check passed for {logic_type}; no duplicate rendered object was found."
            if passed
            else f"Pre-generation add/update check failed for {logic_type}; the rendered object already appears in collected router output."
        ),
        "details": {
            "logic_type": logic_type,
            "intent_type": intent_type,
            "expected_pre_state": "absent_or_non_conflicting_before_add",
            "checked_values": identifiers,
            "matched_values": evidence,
        },
    }


def run_generic_post_verification(logic_type: str, state: dict, parameters: dict, intent_type: str | None = None) -> dict:
    raw_text = _state_text(state)
    identifiers = _important_parameter_values(parameters)
    evidence = _matching_values(raw_text, identifiers)
    is_delete = _is_delete_intent(intent_type) or _expects_absent(logic_type)

    if is_delete:
        passed = not _has_sufficient_evidence(identifiers, evidence)
        return {
            "passed": passed,
            "message": (
                f"Post-deployment delete verification passed for {logic_type}; the rendered object identifiers are absent."
                if passed
                else f"Post-deployment delete verification failed for {logic_type}; collected router output still contains {', '.join(evidence)}."
            ),
            "details": {
                "logic_type": logic_type,
                "intent_type": intent_type,
                "expected_post_state": "absent_after_delete",
                "checked_values": identifiers,
                "matched_values": evidence,
            },
        }

    passed = _has_sufficient_evidence(identifiers, evidence)
    return {
        "passed": passed,
        "message": (
            f"Post-deployment presence verification passed for {logic_type}; the rendered object identifiers are present."
            if passed
            else f"Post-deployment presence verification failed for {logic_type}; collected router output did not show enough rendered object identifiers."
        ),
        "details": {
            "logic_type": logic_type,
            "intent_type": intent_type,
            "expected_post_state": "present_after_add_or_update",
            "checked_values": identifiers,
            "matched_values": evidence,
        },
    }


def _state_text(value: Any) -> str:
    if isinstance(value, dict):
        return "\n".join(_state_text(item) for item in value.values())
    if isinstance(value, list):
        return "\n".join(_state_text(item) for item in value)
    if value is None:
        return ""
    return str(value).lower()


def _important_parameter_values(parameters: dict) -> list[str]:
    ignored = {"action", "direction", "protocol", "chain_type"}
    values: list[str] = []
    for key, value in (parameters or {}).items():
        if key in ignored or value in (None, "", [], {}):
            continue
        if isinstance(value, list):
            values.extend(str(item) for item in value if item not in (None, ""))
        else:
            values.append(str(value))
    return sorted(set(values), key=lambda item: (len(item), item))


def _matching_values(raw_text: str, values: list[str]) -> list[str]:
    matches: list[str] = []
    for value in values:
        lower = value.lower()
        if lower in raw_text:
            matches.append(value)
            continue
        if _looks_numeric(value) and re.search(rf"(?<!\d){re.escape(lower)}(?!\d)", raw_text):
            matches.append(value)
    return matches


def _has_sufficient_evidence(values: list[str], matches: list[str]) -> bool:
    if not values:
        return False
    if len(values) == 1:
        return bool(matches)
    return len(matches) >= max(1, min(2, len(values)))


def _looks_numeric(value: str) -> bool:
    return bool(re.fullmatch(r"[0-9./:-]+", value))


def _expects_absent(logic_type: str) -> bool:
    logic = (logic_type or "").lower()
    return any(word in logic for word in DELETE_WORDS)


def _expects_present(logic_type: str) -> bool:
    logic = (logic_type or "").lower()
    return any(word in logic for word in PRESENT_WORDS)


def _is_delete_intent(intent_type: str | None) -> bool:
    intent = (intent_type or "").lower()
    return intent.startswith("delete_") or intent.startswith("remove_") or intent.startswith("disable_")
