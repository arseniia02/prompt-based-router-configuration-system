import re
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from ..models.router_connection import RouterConnection
from ..models.network_policy import NetworkPolicy
from .ai_service import enhance_app_help_response_with_ai, enhance_generation_sections_with_ai, extract_intent_with_ai
from .deployment_service import deploy_configuration_to_router
from .policy_service import find_policy
from .risk_service import calculate_risk
from .router_state_service import (
    collect_and_store_state,
    state_to_dict,
    user_visible_command_details_for_codes,
    user_visible_command_outputs,
    user_visible_command_texts_for_codes,
)
from .template_service import get_template_by_code, render_template_commands
from .validation_service import summarize_validation, validate_intent_parameters, validate_rendered_commands
from .verification_service import find_verification_requirement
from .handler_registry import run_pre_generation_handler
from .audit_service import create_audit_log


PENDING_GENERATIONS: dict[str, dict] = {}


def process_configuration_request(db: Session, request_data) -> dict:
    router = db.get(RouterConnection, UUID(request_data.router_id))
    if not router:
        raise ValueError("Router not found.")
    refinement_messages = getattr(request_data, "refinement_messages", []) or []
    conversation_context = getattr(request_data, "conversation_context", []) or []
    extraction_text = _build_request_context(request_data.request_text, refinement_messages)
    if _is_app_help_request(extraction_text):
        return prepare_app_help_response(
            request_data.ai_provider,
            request_data.ai_model,
            user_question=request_data.request_text,
            conversation_context=conversation_context,
        )
    if _is_general_assistant_question(request_data.request_text, conversation_context):
        return prepare_app_help_response(
            request_data.ai_provider,
            request_data.ai_model,
            user_question=request_data.request_text,
            conversation_context=conversation_context,
        )
    if _is_current_state_request(extraction_text):
        return prepare_current_router_state_request(router, request_data.ai_provider, request_data.ai_model)
    policy_catalog = _active_policy_catalog(db)
    ai_intent = extract_intent_with_ai(
        extraction_text,
        provider=request_data.ai_provider,
        model=request_data.ai_model,
        selected_domain=request_data.configuration_domain,
        policy_catalog=policy_catalog,
    )
    if ai_intent.get("error"):
        raise ValueError("AI intent extraction failed: " + ai_intent.get("error"))

    ai_intent = _normalize_extracted_intent(ai_intent, extraction_text, request_data.configuration_domain, policy_catalog)
    parameters = ai_intent.get("parameters") or {}
    policy = find_policy(db, ai_intent.get("configuration_domain"), ai_intent.get("intent_type"))
    if not policy:
        raise ValueError(
            "No active network policy matches the extracted intent "
            f"(configuration_domain={ai_intent.get('configuration_domain')}, intent_type={ai_intent.get('intent_type')})."
        )

    template = get_template_by_code(db, policy.recommended_template_code)
    if not template:
        raise ValueError("Recommended configuration template is not available.")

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
    extracted_state = state_to_dict(pre_state)
    state_validation = _validate_extracted_state(policy, parameters, pre_state, extracted_state)
    commands = render_template_commands(template, parameters)
    validation_errors = validate_intent_parameters(policy.required_intent_fields or [], parameters)
    validation_errors.extend(validate_rendered_commands(commands))
    if state_validation.get("passed") is False:
        validation_errors.append(state_validation.get("message") or "Router state validation failed.")
    risk = calculate_risk(policy, validation_errors)
    command_effect = _describe_command_effect(policy.configuration_domain, policy.intent_type, parameters)
    explanations_context = _build_explanations_context(
        policy=policy,
        template_code=template.template_code,
        parameters=parameters,
        commands=commands,
        command_effect=command_effect,
        validation_result=summarize_validation(validation_errors),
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
    validation_explanation = explanation_sections.get("validation_explanation") or explanations_context["validation_description"]
    risk_explanation = explanation_sections.get("risk_explanation") or explanations_context["risk_description"]
    precheck_commands = user_visible_command_texts_for_codes(db, policy.precheck_command_codes or [])
    precheck_command_details = user_visible_command_details_for_codes(db, policy.precheck_command_codes or [])
    precheck_explanation = _build_precheck_explanation(policy.intent_type, parameters, state_validation, pre_state)
    explanation = (
        f"Configuration explanation\n\n{configuration_explanation}\n\n"
        f"Validation & Risk Summary\n\n"
        f"Validation: {summarize_validation(validation_errors)}\n\n{validation_explanation}\n\n"
        f"Risk: {risk['risk_base_level']}\n\n{risk_explanation}"
    )
    generation_id = str(uuid4())
    requirement = find_verification_requirement(db, template.template_code, policy.intent_type)
    PENDING_GENERATIONS[generation_id] = {
        "router_id": str(router.router_id),
        "generated_commands": commands,
        "template_code": template.template_code,
        "intent_type": policy.intent_type,
        "policy_code": policy.policy_code,
        "rendered_parameters": parameters,
        "verification_command_codes": requirement.verification_command_codes if requirement else [],
        "ai_provider": request_data.ai_provider,
        "ai_model": request_data.ai_model,
        "pre_state_id": pre_state.state_id,
        "validation_passed": not validation_errors,
        "validation_block_reason": state_validation.get("message") or summarize_validation(validation_errors),
    }
    validation_summary = summarize_validation(validation_errors)
    create_audit_log(
        db,
        event_type="configuration_generated",
        event_category="configuration",
        event_status="success" if not validation_errors else "warning",
        event_summary=f"Configuration generated for {policy.policy_name}. Validation: {validation_summary}.",
        router_id=router.router_id,
        event_details={
            "configuration_domain": policy.configuration_domain,
            "intent_type": policy.intent_type,
            "policy_code": policy.policy_code,
            "template_code": template.template_code,
            "validation_result": validation_summary,
            "risk_base_level": risk["risk_base_level"],
        },
    )
    return {
        "generation_id": generation_id,
        "router_id": str(router.router_id),
        "interpreted_intent": ai_intent.get("summary") or extraction_text,
        "configuration_domain": policy.configuration_domain,
        "intent_type": policy.intent_type,
        "selected_policy": policy.policy_name,
        "selected_template_code": template.template_code,
        "validation_result": validation_summary,
        "risk_base_level": risk["risk_base_level"],
        "risk_summary": risk["risk_summary"],
        "generated_commands": commands,
        "explanation": explanation,
        "configuration_explanation": configuration_explanation,
        "validation_explanation": validation_explanation,
        "risk_explanation": risk_explanation,
        "extracted_state_summary": explanations_context["extracted_state_summary"],
        "state_validation_result": state_validation,
        "precheck_commands": precheck_commands,
        "precheck_command_details": precheck_command_details,
        "precheck_command_outputs": user_visible_command_outputs(pre_state.raw_command_outputs),
        "precheck_explanation": precheck_explanation,
        "precheck_ai_extraction_status": pre_state.ai_extraction_status,
        "requires_authorization": True,
        "mfa_required": False,
    }


def prepare_current_router_state_request(router, ai_provider: str | None = None, ai_model: str | None = None) -> dict:
    generation_id = str(uuid4())
    PENDING_GENERATIONS[generation_id] = {
        "operation_type": "current_state",
        "router_id": str(router.router_id),
        "ai_provider": ai_provider,
        "ai_model": ai_model,
    }
    return {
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


def prepare_app_help_response(
    ai_provider: str | None = None,
    ai_model: str | None = None,
    user_question: str | None = None,
    conversation_context: list[dict] | None = None,
) -> dict:
    fallback = (
        "I can help you inspect current router state, generate VyOS configuration from a natural-language request, "
        "validate parameters and router state before deployment, summarize risk, request authorization, deploy approved commands, "
        "and verify the result afterward. For example, you can ask: 'Show the router state', "
        "'Create VLAN 20 on eth1 with IP address 192.168.20.1/24 and description Student_VLAN_20', or "
        "'Configure source NAT for 192.168.10.0/24 through eth2'. To begin safely, you can ask me to show the current router state first."
    )
    response = enhance_app_help_response_with_ai(
        {
            "fallback_response": fallback,
            "supported_flows": [
                "authorized current router state collection",
                "configuration generation",
                "pre-generation validation",
                "risk explanation",
                "approval before deployment",
                "post-deployment verification",
                "high-level audit logging",
            ],
            "example_prompts": [
                "Show the router state.",
                "Create VLAN 20 on eth1 with IP address 192.168.20.1/24 and description Student_VLAN_20.",
                "Configure source NAT for 192.168.10.0/24 through eth2.",
            ],
            "user_question": user_question or "What can this application do?",
            "conversation_context": _compact_conversation_context(conversation_context or []),
        },
        ai_provider,
        ai_model,
    )
    return {
        "operation_type": "app_help",
        "generation_id": str(uuid4()),
        "router_id": None,
        "interpreted_intent": "Explain application capabilities.",
        "configuration_domain": "general",
        "intent_type": "app_help",
        "selected_policy": "Application Help",
        "selected_template_code": None,
        "validation_result": "Not applicable",
        "risk_base_level": "none",
        "risk_summary": "No router configuration change is requested.",
        "generated_commands": [],
        "explanation": response,
        "configuration_explanation": response,
        "validation_explanation": "No validation is required because this is an informational assistant response.",
        "risk_explanation": "No deployment risk is introduced because no router commands are generated.",
        "extracted_state_summary": None,
        "state_validation_result": {"passed": None, "message": "No router-state validation is needed for help."},
        "precheck_commands": [],
        "precheck_command_details": [],
        "precheck_command_outputs": {},
        "precheck_explanation": response,
        "precheck_ai_extraction_status": "not_applicable",
        "requires_authorization": False,
        "mfa_required": False,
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
        "requires_authorization": False,
        "mfa_required": False,
    }


def _is_current_state_request(request_text: str) -> bool:
    text = (request_text or "").lower()
    normalized = re.sub(r"[^a-z0-9]+", " ", text).strip()
    tokens = set(normalized.split())
    change_words = ("configure", "set ", "add ", "delete", "remove", "change", "create", "commit", "save")
    if any(word in text for word in change_words):
        return False
    state_phrases = (
        "show current state",
        "current state",
        "show router state",
        "router state",
        "show current router",
        "what is configured",
        "what do we have",
        "show what we have",
        "show interfaces",
        "show routes",
        "show status",
        "state show",
        "router show",
        "device state",
        "current configuration",
    )
    if any(phrase in text for phrase in state_phrases):
        return True
    show_words = {"show", "view", "display", "check", "inspect", "see", "get"}
    target_words = {"state", "status", "router", "device", "interfaces", "interface", "routes", "routing", "nat", "firewall", "configuration"}
    return bool(tokens & show_words) and bool(tokens & target_words)


def _is_app_help_request(request_text: str) -> bool:
    text = (request_text or "").lower()
    normalized = re.sub(r"[^a-z0-9]+", " ", text).strip()
    tokens = set(normalized.split())
    help_phrases = (
        "what can you do",
        "what can this app do",
        "what does this app do",
        "how to use",
        "how do i use",
        "help me",
        "show examples",
        "give examples",
        "what should i ask",
        "what can i ask",
        "capabilities",
    )
    if any(phrase in text for phrase in help_phrases):
        return True
    return bool(tokens & {"help", "examples", "capabilities"}) and not bool(tokens & {"configure", "set", "add", "delete", "remove", "change", "create"})


def _is_general_assistant_question(request_text: str, conversation_context: list[dict]) -> bool:
    text = (request_text or "").strip().lower()
    normalized = re.sub(r"[^a-z0-9]+", " ", text).strip()
    tokens = set(normalized.split())
    if not normalized:
        return False

    # Keep real router work in the configuration pipeline even when phrased as a question.
    action_words = {"configure", "set", "add", "delete", "remove", "change", "create", "enable", "disable", "commit", "save"}
    router_object_words = {
        "vlan", "interface", "route", "nat", "dns", "dhcp", "firewall", "acl", "ssh",
        "subnet", "gateway", "rule", "policy",
    }
    if tokens & action_words and tokens & router_object_words:
        return False

    follow_up_phrases = {
        "what else",
        "anything else",
        "what more",
        "show more",
        "more examples",
        "what next",
        "next",
        "and what else",
        "what about more",
    }
    if normalized in follow_up_phrases or normalized.startswith("what else"):
        return _last_assistant_was_help(conversation_context)

    question_starters = {"what", "how", "why", "when", "where", "which", "can", "could", "should"}
    system_words = {"app", "application", "system", "tool", "assistant", "use", "do", "help", "example", "examples", "capability", "capabilities"}
    return bool(tokens & question_starters) and bool(tokens & system_words)


def _last_assistant_was_help(conversation_context: list[dict]) -> bool:
    for item in reversed(conversation_context or []):
        if item.get("role") != "assistant":
            continue
        operation_type = str(item.get("operation_type") or "").lower()
        intent_type = str(item.get("intent_type") or "").lower()
        text = str(item.get("text") or "").lower()
        return operation_type == "app_help" or intent_type == "app_help" or "what the application can do" in text or "example prompts" in text
    return False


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


def _build_request_context(request_text: str, refinement_messages: list[str]) -> str:
    refinements = [message.strip() for message in refinement_messages if message and message.strip()]
    if not refinements:
        return request_text
    lines = [
        "Original request:",
        request_text,
        "",
        "Refinement messages:",
    ]
    for index, message in enumerate(refinements, start=1):
        lines.append(f"{index}. {message}")
    lines.extend(
        [
            "",
            "Use the original request together with all refinement messages to infer the final intended configuration.",
            "Later refinement messages override earlier details if they conflict.",
            "Choose one final configuration_domain and one final intent_type from the active policy catalog.",
            "Extract parameters for that final intent only.",
        ]
    )
    return "\n".join(lines)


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

    if (normalized.get("configuration_domain"), normalized.get("intent_type")) not in valid_pairs:
        fallback = _infer_policy_from_request(request_text, selected_domain, valid_pairs)
        if fallback:
            normalized["configuration_domain"], normalized["intent_type"] = fallback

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


def _infer_policy_from_request(
    request_text: str,
    selected_domain: str | None,
    valid_pairs: set[tuple[str, str]],
) -> tuple[str, str] | None:
    text = request_text.lower()
    if "vlan" in text and any(word in text for word in ["create", "add", "configure", "set"]):
        pair = ("network_segmentation", "create_vlan_subinterface")
        if pair in valid_pairs:
            return pair
    selected = _normalize_value(selected_domain)
    if selected:
        domain_pairs = [pair for pair in valid_pairs if pair[0] == selected]
        if len(domain_pairs) == 1:
            return domain_pairs[0]
    return None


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


def _validate_extracted_state(policy, parameters: dict, pre_state, extracted_state: dict) -> dict:
    if not pre_state.router_reachable:
        return {
            "passed": None,
            "message": "Router state validation could not run because the router was not reachable during pre-generation collection.",
            "details": {"router_status": pre_state.router_status},
        }
    result = run_pre_generation_handler(policy.conflict_check_type, extracted_state, parameters, policy.intent_type)
    if pre_state.ai_extraction_status != "completed":
        result.setdefault("details", {})
        result["details"]["ai_extraction_status"] = pre_state.ai_extraction_status
        result["details"]["router_status"] = pre_state.router_status
        if result.get("passed") is None:
            result["message"] = "Router state was collected, but AI extraction did not return structured state for validation."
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


def authorize_and_deploy(db: Session, authorization_data) -> dict:
    pending = PENDING_GENERATIONS.get(authorization_data.generation_id)
    if not pending:
        raise ValueError("Generation result is not available for deployment authorization.")
    router = db.get(RouterConnection, UUID(pending["router_id"]))
    if not router:
        raise ValueError("Router not found.")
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
    if pending.get("validation_passed") is False:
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
    )
