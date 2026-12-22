import re
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from ..models.router_connection import RouterConnection
from ..models.network_policy import NetworkPolicy
from ..schemas.configuration_schema import ClassifiedMessage, RequestType
from .ai_service import enhance_generation_sections_with_ai, extract_intent_with_ai
from .deployment_service import deploy_configuration_to_router
from .policy_service import find_policy
from .risk_service import calculate_risk
from .router_state_service import (
    collect_and_store_state,
    state_available,
    state_to_dict,
    user_visible_command_details_for_codes,
    user_visible_command_outputs,
    user_visible_command_texts_for_codes,
)
from .template_service import get_template_by_code, render_template_commands
from .validation_service import summarize_validation, validate_intent_parameters, validate_rendered_commands
from .verification_service import find_verification_requirement
from .handler_registry import run_pre_generation_handler
from .checks.dhcp_checks import DHCP_DELETIONS, dhcp_removal_plan
from .checks.interface_checks import INTERFACE_INTENTS, WAN_DHCP_INTENTS
from .checks.route_checks import ROUTE_INTENTS, WAN_INTENTS, WAN_REMOVE, wan_removal_commands
from .checks.nat_checks import NAT_INTENTS
from .checks.dns_checks import DNS_INTENTS
from .checks.vlan_checks import gateway_delete_command, unsafe_vlan_removal
from .audit_service import create_audit_log




def configuration_domain_label(value: str) -> str:
    labels = {
        "access_control": "Access Control List (ACL)",
        "connectivity": "Connectivity",
        "interface": "Interface",
        "nat": "Network Address Translation (NAT)",
        "network_segmentation": "Network Segmentation (VLAN)",
        "routing": "Routing",
        "services": "Services",
        "vlan": "VLAN",
    }
    return labels.get(value, value.replace("_", " ").title())


def _domain_mismatch(selected: str, required: str) -> str:
    target = required.replace("_", " ").title()
    return (f"No supported configuration operation matches this request under the active policies in {selected}. "
            f"Select {target} in Configuration Domain and submit the request again.")


class RouterEndpointChanged(ValueError):
    pass


def router_endpoint(router):
    return {"management_ip": str(router.management_ip), "ssh_port": router.ssh_port}


def check_router_endpoint(router, snapshot):
    if (snapshot.get("router_id") != str(router.router_id)
            or snapshot.get("endpoint") != router_endpoint(router)):
        raise RouterEndpointChanged("The router endpoint changed or was not saved. Generate a new request.")


def process_configuration_request(db: Session, request_data) -> dict:
    refinements = getattr(request_data, "refinement_messages", []) or []
    latest = refinements[-1] if refinements else request_data.request_text
    context = _compact_conversation_context(getattr(request_data, "conversation_context", []))
    if refinements:
        context.append({"role": "user", "text": "\n".join([request_data.request_text, *refinements[:-1]])})
    extraction_text = "\n".join([request_data.request_text, *refinements])
    selected_domain = _normalize_value(request_data.configuration_domain)
    active_catalog = _active_policy_catalog(db)
    policy_catalog = active_catalog
    domain_hints = {}
    if selected_domain:
        for policy in policy_catalog:
            domain = policy["configuration_domain"]
            if domain != selected_domain:
                domain_hints.setdefault(domain, []).append(policy["intent_type"])
        policy_catalog = [policy for policy in policy_catalog if policy["configuration_domain"] == selected_domain]
    ai_intent = extract_intent_with_ai(
        latest,
        conversation_context=context,
        provider=request_data.ai_provider,
        model=request_data.ai_model,
        selected_domain=selected_domain,
        policy_catalog=active_catalog,
    )
    if isinstance(ai_intent, dict) and ai_intent.get("error"):
        raise ValueError("The AI service could not process this message. Please try again.")
    # A direct action can only short-circuit to a diagnostic, never authorize work.
    direct = re.match(
        r"^\s*(?:(?:can|could|would) you\s+)?(?:please\s+)?"
        r"(add|create|configure|set up|set|update|change|enable|disable|remove|delete)\s+"
        r"(?:(?:a|an|the)\s+)?(vlan|static route|default route|interface|firewall rule|nat|dhcp|dns|ssh)\b",
        latest, re.I,
    )
    if re.search(r"\b(example|explain|hypothetical|meaning|tutorial|sample)\b", latest, re.I):
        direct = None
    if isinstance(ai_intent, dict):
        if ai_intent.get("request_type") == RequestType.EXAMPLE_REQUEST:
            # Require evidence from this turn before displaying suggested configuration prompts.
            quote = ai_intent.get("sample_request_quote")
            if not isinstance(quote, str) or not quote.strip() or quote.strip().casefold() not in latest.casefold():
                return _reply(RequestType.APPLICATION_HELP,
                              "I can explain networking concepts, inspect router state with authorization, "
                              "and help you review proposed changes, risks and verification results. "
                              "Which part would you like to explore?")
            direct = None
        if ai_intent.get("request_type") in ("network_question", "application_help", "out_of_scope", "clarification"):
            # Informational replies cannot carry executable parameters or policy examples.
            ai_intent = {key: ai_intent.get(key) for key in ("request_type", "answer")}
        if ai_intent.get("examples") is None:
            ai_intent["examples"] = []
        if ai_intent.get("parameters") is None:
            ai_intent["parameters"] = {}
    domain_label = (selected_domain or "selected domain").replace("_", " ").title()
    unsupported = f"No active policy in {domain_label} matches this configuration request. Check the configuration domain or choose a supported operation."
    if direct and selected_domain:
        action, target = (part.lower() for part in direct.groups())
        hint = {"vlan": "create_vlan_subinterface", "static route": "add_static_route"}.get(target)
        if hint and action in {"create", "add", "set up"} and not any(p["intent_type"] == hint for p in policy_catalog):
            for domain, intents in domain_hints.items():
                if hint in intents:
                    raise ValueError(_domain_mismatch(domain_label, domain))
    try:
        message = ClassifiedMessage.model_validate(ai_intent)
    except ValueError as exc:
        if direct:
            raise ValueError("I recognized a configuration request but could not identify its policy. Check the selected domain and try again.") from exc
        raise ValueError("The assistant could not classify the message. Please rephrase it.") from exc
    kind = message.request_type
    if kind == RequestType.CONFIGURATION_REQUEST or direct:
        if message.intent_type in domain_hints.get(message.configuration_domain, []):
            raise ValueError(_domain_mismatch(domain_label, message.configuration_domain))
        if kind == RequestType.CONFIGURATION_REQUEST and not message.intent_type:
            raise ValueError(unsupported if selected_domain else "No active network policy matches this configuration request.")
        if direct and kind == RequestType.OUT_OF_SCOPE:
            raise ValueError(unsupported)
    if kind not in (RequestType.CONFIGURATION_REQUEST, RequestType.CURRENT_STATE):
        answer = (message.answer or "").strip()
        if kind == RequestType.EXAMPLE_REQUEST:
            domains = {p["intent_type"]: p["configuration_domain"] for p in active_catalog}
            examples = []
            for item in message.examples:
                domain = domains.get(item.get("intent_type"))
                text = item.get("text", "").strip()
                if domain and text:
                    examples.append(f"Configuration Domain: {configuration_domain_label(domain)}\n{text}")
            if not examples:
                return _reply(kind, "I couldn't match an example to an active policy. Please specify the operation you want to see.")
            answer = "\n\n".join(filter(None, [answer, *examples]))
        return _reply(kind, answer or "Could you clarify what you would like to know?")
    if not request_data.router_id:
        return _reply(RequestType.CLARIFICATION, "Select a router before requesting a change or inspecting its state.")
    router = db.get(RouterConnection, UUID(request_data.router_id))
    if not router:
        raise ValueError("Router not found.")
    if kind == RequestType.CURRENT_STATE:
        return prepare_current_router_state_request(router, request_data.ai_provider, request_data.ai_model)

    ai_intent = _normalize_extracted_intent(message.model_dump(), extraction_text, selected_domain, policy_catalog)
    warning = unsafe_vlan_removal(ai_intent["intent_type"])
    if warning:
        return _reply(RequestType.CLARIFICATION, warning)
    parameters = ai_intent.get("parameters") or {}
    if ai_intent["intent_type"] == "configure_wan_static" and parameters.get("dns_servers") is None:
        parameters.pop("dns_servers", None)
    policy = find_policy(db, ai_intent.get("configuration_domain"), ai_intent.get("intent_type"))
    if not policy:
        raise ValueError(
            "No active network policy matches the extracted intent "
            f"(configuration_domain={ai_intent.get('configuration_domain')}, intent_type={ai_intent.get('intent_type')})."
        )

    missing = validate_intent_parameters(policy.required_intent_fields or [], parameters)
    if missing:
        fields = ", ".join(name.replace("_", " ") for name in missing)
        return _reply(RequestType.CLARIFICATION, f"Please provide the following for {policy.policy_name}: {fields}.")

    template = get_template_by_code(db, policy.recommended_template_code)
    if not template:
        raise ValueError("Recommended configuration template is not available.")

    endpoint = router_endpoint(router)
    pre_state = collect_and_store_state(
        db,
        router=router,
        collection_phase="pre_generation",
        command_codes=policy.precheck_command_codes or [],
        ai_provider=request_data.ai_provider,
        ai_model=request_data.ai_model,
        related_intent_type=policy.intent_type,
        related_policy_code=policy.policy_code,
        related_template_code=template.template_code,
    )
    if not state_available(pre_state):
        return _reply(RequestType.CLARIFICATION, "Router state is unavailable or incomplete. Check the router connection and retry.")
    extracted_state = state_to_dict(pre_state)
    validate_first = policy.intent_type in NAT_INTENTS | DNS_INTENTS | WAN_INTENTS | WAN_DHCP_INTENTS or policy.intent_type in DHCP_DELETIONS
    commands = [] if validate_first else render_template_commands(template, parameters)
    state_validation = _validate_extracted_state(policy, parameters, pre_state, extracted_state, commands)
    if validate_first:
        if not state_validation.get("passed"):
            return _reply(RequestType.CLARIFICATION, state_validation["message"])
        if policy.intent_type == WAN_REMOVE:
            parameters = {**parameters, "isp_gateway": state_validation["details"]["isp_gateway"]}
            commands = wan_removal_commands(parameters)
        else:
            commands = render_template_commands(template, parameters)
    if policy.intent_type == "change_vlan_gateway_ip":
        if state_validation.get("passed") is not True:
            return _reply(RequestType.CLARIFICATION, state_validation["message"])
        old = state_validation["details"]["previous_gateway"]
        if old.split("/")[0] == endpoint["management_ip"]:
            return _reply(RequestType.CLARIFICATION, "Cannot replace the active SSH management address.")
        parameters = {**parameters, "previous_gateway": old}
        commands.insert(1, gateway_delete_command(parameters, old))
    removal_notice = state_validation["message"] if policy.intent_type in DHCP_DELETIONS else ""
    if policy.intent_type == "remove_dhcp_subnet" and state_validation.get("passed") is True:
        try:
            delete_command, removal_notice = dhcp_removal_plan(
                extracted_state["raw_command_outputs"].get("show configuration commands"), parameters
            )
            commands = ["configure", delete_command, "commit", "save", "exit"]
        except ValueError as error:
            state_validation = {"passed": False, "message": str(error)}
    validation_errors = validate_rendered_commands(commands)
    if state_validation.get("passed") is not True:
        validation_errors.append(state_validation.get("message") or "Router state validation failed.")
    risk = calculate_risk(policy, validation_errors)
    if removal_notice and risk["risk_base_level"] in ("low", "medium"):
        risk.update(risk_base_level="high", risk_summary="High risk. " + removal_notice)
    validation_summary = summarize_validation(validation_errors)
    command_effect = _describe_command_effect(policy.configuration_domain, policy.intent_type, parameters)
    explanations_context = _build_explanations_context(
        policy=policy,
        template_code=template.template_code,
        parameters=parameters,
        commands=commands,
        command_effect=command_effect,
        validation_result=validation_summary,
        validation_errors=validation_errors,
        state_validation=state_validation,
        pre_state=pre_state,
        risk=risk,
    )
    explanation_sections = enhance_generation_sections_with_ai(
        explanations_context,
        request_data.ai_provider,
        request_data.ai_model,
    )
    configuration_explanation = explanation_sections.get("configuration_explanation") or explanations_context["configuration_description"]
    if removal_notice:
        configuration_explanation = removal_notice
    validation_explanation = explanation_sections.get("validation_explanation") or explanations_context["validation_description"]
    risk_explanation = explanation_sections.get("risk_explanation") or explanations_context["risk_description"]
    precheck_commands = user_visible_command_texts_for_codes(db, policy.precheck_command_codes or [])
    precheck_command_details = user_visible_command_details_for_codes(db, policy.precheck_command_codes or [])
    precheck_explanation = _build_precheck_explanation(policy.intent_type, parameters, state_validation, pre_state)
    if pre_state.ai_extraction_status == "not_available" and pre_state.ai_extraction_notes:
        precheck_explanation += f"\nAI extraction: {pre_state.ai_extraction_notes}"
    explanation = (
        f"Configuration explanation\n\n{configuration_explanation}\n\n"
        f"Validation & Risk Summary\n\n"
        f"Validation: {validation_summary}\n\n{validation_explanation}\n\n"
        f"Risk: {risk['risk_base_level']}\n\n{risk_explanation}"
    )
    generation_id = str(uuid4())
    requirement = find_verification_requirement(db, template.template_code, policy.intent_type)
    preview = {
        "validation_result": validation_summary,
        "validation_explanation": validation_explanation,
        "risk_explanation": risk_explanation,
        "precheck_explanation": precheck_explanation,
    }
    snapshot = {
        **preview,
        "endpoint": endpoint,
        "router_id": str(router.router_id),
        "generated_commands": commands,
        "template_code": template.template_code,
        "intent_type": policy.intent_type,
        "policy_code": policy.policy_code,
        "rendered_parameters": parameters,
        "verification_command_codes": requirement.verification_command_codes if requirement else [],
        "ai_provider": request_data.ai_provider,
        "ai_model": request_data.ai_model,
        "pre_state_id": str(pre_state.state_id),
        "validation_passed": not validation_errors,
        "validation_block_reason": state_validation.get("message") or validation_summary,
    }
    return {
        **preview,
        "request_type": RequestType.CONFIGURATION_REQUEST.value,
        "_snapshot": snapshot,
        "generation_id": generation_id,
        "router_id": str(router.router_id),
        "interpreted_intent": ai_intent.get("summary") or extraction_text,
        "configuration_domain": policy.configuration_domain,
        "intent_type": policy.intent_type,
        "selected_policy": policy.policy_name,
        "selected_template_code": template.template_code,
        "risk_base_level": risk["risk_base_level"],
        "risk_summary": risk["risk_summary"],
        "generated_commands": commands,
        "explanation": explanation,
        "configuration_explanation": configuration_explanation,
        "extracted_state_summary": explanations_context["extracted_state_summary"],
        "state_validation_result": state_validation,
        "precheck_commands": precheck_commands,
        "precheck_command_details": precheck_command_details,
        "precheck_command_outputs": user_visible_command_outputs(pre_state.raw_command_outputs),
        "precheck_ai_extraction_status": pre_state.ai_extraction_status,
        "requires_authorization": True,
        "mfa_required": False,
    }


def prepare_current_router_state_request(router, ai_provider: str | None = None, ai_model: str | None = None) -> dict:
    generation_id = str(uuid4())
    snapshot = {
        "endpoint": router_endpoint(router),
        "operation_type": "current_state",
        "router_id": str(router.router_id),
        "ai_provider": ai_provider,
        "ai_model": ai_model,
    }
    return {
        "_snapshot": snapshot,
        "request_type": RequestType.CURRENT_STATE.value,
        "operation_type": "current_state_pending_authorization",
        "generation_id": generation_id,
        "router_id": str(router.router_id),
        "interpreted_intent": "Show current router state.",
        "configuration_domain": "general",
        "intent_type": "show_current_router_state",
        "selected_policy": "Current Router State",
        "selected_template_code": None,
        "validation_result": "Authorization required",
        "risk_base_level": "low",
        "risk_summary": "Reading router state does not change configuration, but it exposes operational device details.",
        "generated_commands": [],
        "explanation": "Authorization is required before current router state details are collected and displayed.",
        "configuration_explanation": "This request will collect current router state only after authorization. No configuration commands will be generated.",
        "validation_explanation": "Validation is not run until the authorized state collection starts.",
        "risk_explanation": "The request is read-only, but authorization is required because router state can expose operational details.",
        "extracted_state_summary": None,
        "state_validation_result": {"passed": None, "message": "Waiting for authorization."},
        "precheck_commands": [],
        "precheck_command_details": [],
        "precheck_command_outputs": {},
        "precheck_explanation": "Authorize this request to collect current router state.",
        "precheck_ai_extraction_status": "not_started",
        "requires_authorization": True,
        "mfa_required": False,
    }


def _reply(kind: RequestType, answer: str) -> dict:
    return {
        "operation_type": "app_help",
        "request_type": kind.value,
        "explanation": answer,
        "generated_commands": [],
        "requires_authorization": False,
    }


def collect_current_router_state(db: Session, *, router, ai_provider: str | None = None, ai_model: str | None = None) -> dict:
    command_codes = [
        "CMD-SHOW-INTERFACES",
        "CMD-SHOW-IP-ROUTE",
        "CMD-SHOW-NAT-SOURCE-RULES",
        "CMD-SHOW-FIREWALL",
        "CMD-SHOW-VERSION",
    ]
    state = collect_and_store_state(
        db,
        router=router,
        collection_phase="baseline",
        command_codes=command_codes,
        ai_provider=ai_provider,
        ai_model=ai_model,
        related_intent_type="show_current_router_state",
        related_policy_code=None,
        related_template_code=None,
    )
    commands = user_visible_command_texts_for_codes(db, command_codes)
    command_details = user_visible_command_details_for_codes(db, command_codes)
    return {
        "operation_type": "current_state",
        "router_id": str(router.router_id),
        "interpreted_intent": "Show current router state.",
        "configuration_domain": "general",
        "intent_type": "show_current_router_state",
        "selected_policy": "Current Router State",
        "selected_template_code": None,
        "validation_result": "Not applicable",
        "risk_base_level": "none",
        "risk_summary": "No configuration change is generated for a current-state request.",
        "generated_commands": [],
        "explanation": "Current router state was collected from safe operational show commands. No configuration was generated or deployed.",
        "configuration_explanation": "Current router state was collected from operational show commands. This request does not change router configuration.",
        "validation_explanation": "Validation is not required because this request only displays current router state.",
        "risk_explanation": "No deployment risk is introduced because no configuration commands are generated.",
        "extracted_state_summary": state.state_summary,
        "state_validation_result": {"passed": True, "message": state.router_status},
        "precheck_commands": commands,
        "precheck_command_details": command_details,
        "precheck_command_outputs": user_visible_command_outputs(state.raw_command_outputs),
        "precheck_explanation": "Current router state collection completed." if state.router_reachable else state.router_status,
        "precheck_ai_extraction_status": state.ai_extraction_status,
        "precheck_ai_extraction_notes": state.ai_extraction_notes if state.ai_extraction_status == "not_available" else None,
        "requires_authorization": False,
        "mfa_required": False,
    }


def _compact_conversation_context(conversation_context: list[dict]) -> list[dict]:
    compacted = []
    for item in (conversation_context or [])[-6:]:
        text = str(item.get("text") or "")[:500]
        compacted.append(
            {
                "role": item.get("role"),
                "operation_type": item.get("operation_type"),
                "intent_type": item.get("intent_type"),
                "selected_policy": item.get("selected_policy"),
                "text": text,
            }
        )
    return compacted


def _active_policy_catalog(db: Session) -> list[dict]:
    policies = (
        db.query(NetworkPolicy)
        .filter(NetworkPolicy.is_active.is_(True))
        .order_by(NetworkPolicy.configuration_domain.asc(), NetworkPolicy.intent_type.asc())
        .all()
    )
    return [
        {
            "configuration_domain": policy.configuration_domain,
            "intent_type": policy.intent_type,
            "policy_name": policy.policy_name,
            "required_intent_fields": policy.required_intent_fields or [],
            "optional_intent_fields": policy.optional_intent_fields or [],
        }
        for policy in policies
    ]


def _normalize_extracted_intent(
    ai_intent: dict,
    request_text: str,
    selected_domain: str | None,
    policy_catalog: list[dict],
) -> dict:
    normalized = dict(ai_intent)
    normalized["configuration_domain"] = _normalize_value(normalized.get("configuration_domain"))
    normalized["intent_type"] = _normalize_value(normalized.get("intent_type"))

    valid_pairs = {
        (policy["configuration_domain"], policy["intent_type"])
        for policy in policy_catalog
    }

    normalized["intent_type"] = _canonicalize_delete_intent(
        normalized.get("configuration_domain"),
        normalized.get("intent_type"),
        valid_pairs,
    )

    pair = (normalized.get("configuration_domain"), normalized.get("intent_type"))
    if pair not in valid_pairs or (selected_domain and pair[0] != selected_domain):
        category = f" in the selected category ({selected_domain})" if selected_domain else ""
        raise ValueError(f"No supported configuration operation matches this request{category}.")

    if normalized.get("intent_type") == "create_vlan_subinterface":
        normalized["parameters"] = _normalize_vlan_parameters(normalized.get("parameters") or {}, request_text)
    normalized["parameters"] = _normalize_common_parameters(
        normalized.get("parameters") or {},
        request_text,
        normalized.get("intent_type"),
    )

    return normalized


def _normalize_value(value: str | None) -> str | None:
    if not value:
        return None
    return str(value).strip().lower().replace("-", "_").replace(" ", "_")


def _canonicalize_delete_intent(
    configuration_domain: str | None,
    intent_type: str | None,
    valid_pairs: set[tuple[str, str]],
) -> str | None:
    canonical_map = {
        "delete_remove_vlan_subinterface_configuration": "delete_create_vlan_subinterface_configuration",
        "delete_remove_static_route_configuration": "delete_add_static_route_configuration",
        "delete_remove_default_route_configuration": "delete_add_default_route_configuration",
        "delete_remove_source_nat_rule_configuration": "delete_add_source_nat_masquerade_configuration",
        "delete_remove_firewall_rule_configuration": "remove_firewall_rule",
        "delete_disable_ssh_service_configuration": "disable_ssh_service",
    }
    canonical = canonical_map.get(intent_type)
    if canonical and configuration_domain and (configuration_domain, canonical) in valid_pairs:
        return canonical
    return intent_type


def _normalize_vlan_parameters(parameters: dict, request_text: str) -> dict:
    normalized = dict(parameters)
    alias_map = {
        "interface": "parent_interface",
        "parent": "parent_interface",
        "base_interface": "parent_interface",
        "ip_address": "vlan_gateway_ip_cidr",
        "address": "vlan_gateway_ip_cidr",
        "ip_cidr": "vlan_gateway_ip_cidr",
        "gateway_ip": "vlan_gateway_ip_cidr",
        "cidr": "vlan_gateway_ip_cidr",
        "description": "vlan_description",
        "name": "vlan_description",
    }
    for source, target in alias_map.items():
        if source in normalized and target not in normalized:
            normalized[target] = normalized[source]

    text = request_text
    if "vlan_id" not in normalized:
        match = re.search(r"\bvlan\s+(\d{1,4})\b", text, re.IGNORECASE)
        if match:
            normalized["vlan_id"] = match.group(1)
    if "parent_interface" not in normalized:
        match = re.search(r"\binterface\s+([A-Za-z0-9./_-]+)\b", text, re.IGNORECASE)
        if match:
            normalized["parent_interface"] = match.group(1)
    if "vlan_gateway_ip_cidr" not in normalized:
        match = re.search(r"\b(\d{1,3}(?:\.\d{1,3}){3}/\d{1,2})\b", text)
        if match:
            normalized["vlan_gateway_ip_cidr"] = match.group(1)
    if "vlan_description" not in normalized:
        match = re.search(r"\bdescription\s+([A-Za-z0-9_-]+)\b", text, re.IGNORECASE)
        if match:
            normalized["vlan_description"] = match.group(1)

    return normalized


def _normalize_common_parameters(parameters: dict, request_text: str, intent_type: str | None) -> dict:
    normalized = dict(parameters)
    if isinstance(normalized.get("protocol"), str):
        normalized["protocol"] = normalized["protocol"].strip().lower()
    text = request_text
    lower_intent = intent_type or ""
    alias_map = {
        "route": "destination_cidr",
        "destination": "destination_cidr",
        "network": "destination_cidr",
        "subnet": "destination_cidr",
        "gateway": "default_gateway",
        "default_gateway_ip": "default_gateway",
        "rule_id": "rule_number",
        "nat_rule": "nat_rule_id",
        "nat_rule_number": "nat_rule_id",
        "firewall_rule": "rule_number",
        "firewall_rule_number": "rule_number",
        "chain": "chain_type",
        "firewall_chain": "chain_type",
        "dhcp_name": "dhcp_network_name",
        "shared_network_name": "dhcp_network_name",
        "dhcp_subnet": "network_cidr",
        "parent": "parent_interface",
        "vlan": "vlan_id",
    }
    for source, target in alias_map.items():
        if source in normalized and target not in normalized:
            normalized[target] = normalized[source]

    if ("route" in lower_intent or "static_route" in lower_intent) and "destination_cidr" not in normalized:
        match = re.search(r"\b(\d{1,3}(?:\.\d{1,3}){3}/\d{1,2})\b", text)
        if match:
            normalized["destination_cidr"] = match.group(1)

    if "nat" in lower_intent and "nat_rule_id" not in normalized:
        match = re.search(r"\b(?:nat\s+)?rule\s+(\d+)\b", text, re.IGNORECASE)
        if match:
            normalized["nat_rule_id"] = match.group(1)
    if "nat" in lower_intent:
        if "nat_description" not in normalized and "description" in normalized:
            normalized["nat_description"] = normalized["description"]
        if "nat_description" not in normalized:
            quoted_match = re.search(r"\bdescription\s+[\"']([^\"']+)[\"']", text, re.IGNORECASE)
            plain_match = re.search(r"\bdescription\s+(.+?)(?:\.|\n|$)", text, re.IGNORECASE)
            match = quoted_match or plain_match
            if match:
                normalized["nat_description"] = match.group(1).strip()

    if ("firewall" in lower_intent or "access_control" in lower_intent) and "rule_number" not in normalized:
        match = re.search(r"\brule\s+(\d+)\b", text, re.IGNORECASE)
        if match:
            normalized["rule_number"] = match.group(1)

    if "chain_type" not in normalized:
        match = re.search(r"\b(input|forward|output)\b", text, re.IGNORECASE)
        if match:
            normalized["chain_type"] = match.group(1).lower()

    if "dhcp" in lower_intent:
        if "network_cidr" not in normalized:
            match = re.search(r"\b(\d{1,3}(?:\.\d{1,3}){3}/\d{1,2})\b", text)
            if match:
                normalized["network_cidr"] = match.group(1)
        if "dhcp_network_name" not in normalized:
            match = re.search(r"\b(?:dhcp|shared network)\s+([A-Za-z0-9_-]+)\b", text, re.IGNORECASE)
            if match:
                normalized["dhcp_network_name"] = match.group(1)

    if "dns" in lower_intent:
        if "dns_servers" not in normalized and "dns_server" in normalized:
            value = normalized["dns_server"]
            normalized["dns_servers"] = value if isinstance(value, list) else [value]
        if "dns_servers" not in normalized:
            matches = re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", text)
            if matches:
                normalized["dns_servers"] = matches
        if "dns_server" not in normalized and "dns_servers" in normalized:
            servers = normalized["dns_servers"]
            if isinstance(servers, list) and servers:
                normalized["dns_server"] = servers[0]

    if "interface" in lower_intent or "vlan" in lower_intent:
        if "interface" not in normalized and "parent_interface" not in normalized:
            match = re.search(r"\b(?:interface|from|on)\s+([A-Za-z0-9./_-]+)\b", text, re.IGNORECASE)
            if match:
                normalized["interface"] = match.group(1)
        if "vlan_id" not in normalized:
            match = re.search(r"\bvlan\s+(\d{1,4})\b", text, re.IGNORECASE)
            if match:
                normalized["vlan_id"] = match.group(1)

    if "delete_" in lower_intent or "remove_" in lower_intent:
        if "parent_interface" not in normalized and "interface" in normalized:
            normalized["parent_interface"] = normalized["interface"]
        if "interface" not in normalized and "parent_interface" in normalized:
            normalized["interface"] = normalized["parent_interface"]

    return normalized


def _describe_command_effect(configuration_domain: str, intent_type: str, parameters: dict) -> str:
    if intent_type == "create_vlan_subinterface":
        return (
            f"Creates VLAN {parameters.get('vlan_id', 'the requested VLAN')} on interface "
            f"{parameters.get('parent_interface', 'the selected parent interface')}, assigns gateway IP "
            f"{parameters.get('vlan_gateway_ip_cidr', 'the requested address')}, and sets description "
            f"{parameters.get('vlan_description', 'if provided')}."
        )
    if intent_type == "add_static_route":
        return (
            f"Adds a static route for {parameters.get('destination_cidr', 'the destination network')} "
            f"through next hop {parameters.get('next_hop', 'the selected next hop')}."
        )
    if configuration_domain == "access_control":
        return "Updates firewall or access-control behavior according to the selected policy and rendered parameters."
    if configuration_domain == "connectivity":
        return "Updates routing, NAT, DHCP, DNS, or interface connectivity according to the selected policy and rendered parameters."
    if configuration_domain == "network_segmentation":
        return "Updates network segmentation or interface separation according to the selected policy and rendered parameters."
    return "Applies the selected router configuration policy using the rendered parameters."


def _validate_extracted_state(policy, parameters: dict, pre_state, extracted_state: dict, commands=()) -> dict:
    if not state_available(pre_state):
        return {
            "passed": False,
            "message": "Router state is unavailable or incomplete. Check the router connection and retry.",
        }
    result = run_pre_generation_handler(
        policy.conflict_check_type, extracted_state, parameters, policy.intent_type,
        commands, getattr(pre_state, "ssh_endpoint", None),
    )
    if pre_state.ai_extraction_status != "completed":
        result.setdefault("details", {})
        result["details"]["ai_extraction_status"] = pre_state.ai_extraction_status
        result["details"]["router_status"] = pre_state.router_status
    if result.get("passed") is None:
        result.update(passed=False, message="The available router state could not confirm the requested operation.")
    return result


def _build_explanations_context(
    policy,
    template_code: str,
    parameters: dict,
    commands: list[str],
    command_effect: str,
    validation_result: str,
    validation_errors: list[str],
    state_validation: dict,
    pre_state,
    risk: dict,
) -> dict:
    validation_text = "Passed" if not validation_errors else "Requires attention: " + "; ".join(validation_errors)
    risk_text = risk.get("risk_summary") or f"{risk.get('risk_base_level', 'unknown').title()} risk."
    parameter_text = ", ".join(f"{key}={value}" for key, value in parameters.items())
    extracted_state_summary = _describe_extracted_state(pre_state, state_validation)
    configuration_description = (
        f"{command_effect} The backend selected policy {policy.policy_name} and template {template_code}. "
        f"Rendered parameters are {parameter_text or 'not available'}."
    )
    validation_description = (
        f"Validation result is {validation_result}. Parameter and command-template checks: {validation_text}. "
        f"Router state check: {state_validation.get('message', 'No router state check message returned')}. "
        f"{extracted_state_summary}"
    )
    risk_description = (
        f"{risk_text} The risk applies to {policy.configuration_domain} / {policy.intent_type} with parameters "
        f"{parameter_text or 'not available'}."
    )
    return {
        "selected_policy": policy.policy_name,
        "selected_domain": policy.configuration_domain,
        "selected_intent_type": policy.intent_type,
        "selected_template_code": template_code,
        "rendered_parameters": parameters,
        "generated_commands": commands,
        "command_effect": command_effect,
        "validation_result": validation_result,
        "validation_errors": validation_errors,
        "state_validation": state_validation,
        "extracted_state_summary": extracted_state_summary,
        "risk": risk,
        "configuration_description": configuration_description,
        "validation_description": validation_description,
        "risk_description": risk_description,
    }


def _describe_extracted_state(pre_state, state_validation: dict) -> str:
    details = state_validation.get("details") or {}
    if state_validation.get("passed") is True:
        checked = details.get("checked_existing_cidrs") or []
        if checked:
            return "Extracted router state was checked against existing networks: " + ", ".join(checked) + "."
        return "Extracted router state did not show a conflicting object for this request."
    if state_validation.get("passed") is False:
        return "Extracted router state showed a conflict that must be resolved before deployment."
    return f"Router state evidence is limited: {state_validation.get('message') or pre_state.router_status}."


def _build_precheck_explanation(intent_type: str, parameters: dict, state_validation: dict, pre_state) -> str:
    if intent_type == "change_vlan_gateway_ip" or intent_type in DHCP_DELETIONS:
        return state_validation["message"]
    if intent_type in INTERFACE_INTENTS | ROUTE_INTENTS | NAT_INTENTS | DNS_INTENTS and state_validation.get("message"):
        return state_validation["message"]
    parameter_text = ", ".join(f"{key}={value}" for key, value in parameters.items()) or "no rendered parameters"
    is_delete = intent_type.startswith("delete_") or intent_type.startswith("remove_") or intent_type.startswith("disable_")
    if not pre_state.router_reachable:
        return f"Pre-generation state collection could not confirm router state because SSH collection failed: {pre_state.router_status}."
    if is_delete:
        expected = "the target object should exist before deletion so the backend can safely remove it"
    else:
        expected = "the target object should be absent or non-conflicting before deployment so the backend does not duplicate existing configuration"
    status = state_validation.get("message") or "No state validation message returned."
    return f"Pre-generation check used rendered parameters ({parameter_text}). For intent {intent_type}, {expected}. Result: {status}"


def execute_authorized_snapshot(db: Session, pending: dict, *, user_id, request_id) -> dict:
    router = db.get(RouterConnection, UUID(pending["router_id"]), populate_existing=True)
    if not router or router.administrative_status != "active":
        raise RouterEndpointChanged("The router is no longer active. Generate a new request.")
    check_router_endpoint(router, pending)
    if pending.get("operation_type") == "current_state":
        state_result = collect_current_router_state(
            db,
            router=router,
            ai_provider=pending.get("ai_provider"),
            ai_model=pending.get("ai_model"),
        )
        return {
            **state_result,
            "deployment_status": "not_applicable",
            "verification_status": "not_applicable",
            "checked_state_sections": ["interfaces_data", "routing_data", "nat_data", "access_control_data", "system_info"],
            "verification_summary": "Current router state was collected after authorization.",
            "final_explanation": "Authorization succeeded. The backend collected current router state using read-only operational commands.",
            "verification_commands": state_result.get("precheck_commands", []),
            "verification_command_details": state_result.get("precheck_command_details", []),
            "verification_command_outputs": state_result.get("precheck_command_outputs", {}),
        }
    if pending.get("validation_passed") is not True:
        create_audit_log(
            db,
            event_type="deployment_blocked",
            event_category="deployment",
            event_status="failed",
            event_summary="Deployment approval was blocked because pre-generation validation failed.",
            router_id=router.router_id,
            event_details={
                "intent_type": pending.get("intent_type"),
                "template_code": pending.get("template_code"),
                "reason": pending.get("validation_block_reason"),
            },
        )
        raise ValueError(
            "Deployment approval is blocked because pre-generation validation failed: "
            + (pending.get("validation_block_reason") or "validation did not pass.")
        )
    return deploy_configuration_to_router(
        db,
        router=router,
        generated_commands=pending["generated_commands"],
        template_code=pending["template_code"],
        intent_type=pending["intent_type"],
        policy_code=pending["policy_code"],
        rendered_parameters=pending["rendered_parameters"],
        verification_command_codes=pending["verification_command_codes"],
        ai_provider=pending.get("ai_provider"),
        ai_model=pending.get("ai_model"),
        user_id=user_id,
        request_id=request_id,
    )
