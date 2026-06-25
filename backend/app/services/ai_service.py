import json

import requests
from requests import RequestException

from ..config import settings


def _provider(provider: str | None) -> str:
    return (provider or settings.ai_provider or "openai").lower()


def extract_intent_with_ai(
    request_text: str,
    provider: str | None = None,
    model: str | None = None,
    selected_domain: str | None = None,
    policy_catalog: list[dict] | None = None,
) -> dict:
    prompt = _build_intent_extraction_prompt(request_text, selected_domain, policy_catalog or [])
    return _call_ai_json(prompt, provider=provider, model=model)


def _build_intent_extraction_prompt(request_text: str, selected_domain: str | None, policy_catalog: list[dict]) -> str:
    catalog_by_domain: dict[str, list[dict]] = {}
    for policy in policy_catalog:
        catalog_by_domain.setdefault(policy["configuration_domain"], []).append(policy)

    catalog_lines = []
    for domain, policies in catalog_by_domain.items():
        catalog_lines.append(f"{domain}:")
        for policy in policies:
            required = _format_catalog_fields(policy.get("required_intent_fields") or [])
            optional = _format_catalog_fields(policy.get("optional_intent_fields") or [])
            catalog_lines.append(
                f"- intent_type={policy['intent_type']} | policy_name={policy['policy_name']} "
                f"| required_fields=[{required}] | optional_fields=[{optional}]"
            )

    selected_domain_instruction = (
        f"The frontend preselected configuration_domain='{selected_domain}'. "
        "Prefer this domain when the request fits any intent in that domain-specific group. "
        "If the request clearly belongs to another listed domain, choose the better matching domain from the catalog."
        if selected_domain
        else "No domain was preselected. Decide the configuration_domain from the request, using only the domain groups in the catalog."
    )

    return (
        "You are an intent extractor for a VyOS router configuration automation system.\n"
        "Return only valid JSON. Do not include Markdown, explanations, or code fences.\n"
        "The JSON must have exactly these keys: configuration_domain, intent_type, parameters, summary.\n"
        "configuration_domain and intent_type must be copied exactly from the allowed active policy catalog below.\n"
        "The catalog can contain up to 100 active intent types: the original configuration intents plus object-level delete/remove counterparts. "
        "When the user says delete, remove, clear, or undo a configuration object, prefer the matching delete_<original_intent>_configuration intent if it exists. "
        "Deletion intents must remove the full logical object, not just one field such as an IP address, description, action, or next hop.\n"
        f"{selected_domain_instruction}\n"
        "Choose intent_type only from the selected/chosen domain-specific intent group. "
        "If a request mentions VLAN, subinterface, gateway IP, or interface description for a VLAN, choose from the network_segmentation group. "
        "For example, creating VLAN 10 on eth1 with 192.168.10.1/24 and description Student_VLAN is "
        "configuration_domain='network_segmentation' and intent_type='create_vlan_subinterface'.\n"
        "Extract parameter names using the policy required_fields and optional_fields. "
        "For create_vlan_subinterface requests, use exactly parent_interface, vlan_id, vlan_gateway_ip_cidr, and vlan_description.\n"
        "Allowed active policy catalog:\n"
        + "\n".join(catalog_lines)
        + "\nUser request:\n"
        + request_text
    )


def _format_catalog_fields(fields: list) -> str:
    return ", ".join(field if isinstance(field, str) else json.dumps(field, sort_keys=True) for field in fields)


def extract_router_state_with_ai(raw_outputs: dict, provider: str | None = None, model: str | None = None) -> dict:
    prompt = "Extract structured router state JSON from command outputs: " + json.dumps(raw_outputs)
    return _call_ai_json(prompt, provider=provider, model=model)


def enhance_explanation_with_ai(context: dict, provider: str | None = None, model: str | None = None) -> str:
    prompt = (
        "You are explaining a router configuration generation result to a network engineer.\n"
        "Use only the backend context below. Do not add facts that are not in the context.\n"
        "Write a short, specific explanation in this exact structure:\n"
        "What will change: one sentence using the real parameters.\n"
        "Commands: one sentence explaining what the generated commands will do.\n"
        "Validation: one sentence with the validation result.\n"
        "Risk: one sentence explaining the risk for this exact domain and intent.\n"
        "Keep it concise. Do not use markdown headings, numbered lists, or long paragraphs.\n"
        "Backend context:\n"
        + json.dumps(context, sort_keys=True)
    )
    try:
        result = _call_ai_text(prompt, provider=provider, model=model)
    except RequestException:
        result = None
    return result or context.get("fallback_explanation", "Configuration result returned by backend.")


def enhance_generation_sections_with_ai(context: dict, provider: str | None = None, model: str | None = None) -> dict:
    prompt = (
        "You are enhancing backend-generated explanations for a router configuration automation result.\n"
        "Use only the backend context. Do not invent router facts. If router state extraction is unavailable, say it is unavailable.\n"
        "Return only valid JSON with exactly these keys: configuration_explanation, validation_explanation, risk_explanation.\n"
        "configuration_explanation: 2-4 sentences. Explain what will change, how the rendered commands apply it, and include real parameters.\n"
        "validation_explanation: 2-4 sentences. Explain parameter/template validation and router-state validation. Include extracted state findings in natural language, not raw JSON.\n"
        "risk_explanation: 2-4 sentences. Explain the domain/intent-specific risk using risk_reason, adjustment rules, and real parameters.\n"
        "Avoid markdown headings and numbered lists. Keep wording clear for a network engineer.\n"
        "Backend context:\n"
        + json.dumps(context, sort_keys=True)
    )
    result = _call_ai_json(prompt, provider=provider, model=model)
    if result.get("error"):
        return {
            "configuration_explanation": context.get("configuration_description", ""),
            "validation_explanation": context.get("validation_description", ""),
            "risk_explanation": context.get("risk_description", ""),
        }
    return result


def enhance_post_deployment_explanation_with_ai(context: dict, provider: str | None = None, model: str | None = None) -> str:
    prompt = (
        "You are explaining a post-deployment router verification result to a network engineer.\n"
        "Use only the backend context. Do not invent router facts. Do not hide failed or invalid command output.\n"
        "Write 3-5 short sentences. Explain: deployment status, which verification commands were sent, what the returned output means, "
        "which state sections were checked, and why the verification passed or failed for this exact intent and parameters.\n"
        "Avoid markdown headings and numbered lists.\n"
        "Backend context:\n"
        + json.dumps(context, sort_keys=True)
    )
    try:
        result = _call_ai_text(prompt, provider=provider, model=model)
    except RequestException:
        result = None
    return result or context.get("fallback_explanation", "Deployment completed and post-deployment verification was evaluated.")


def enhance_app_help_response_with_ai(context: dict, provider: str | None = None, model: str | None = None) -> str:
    prompt = (
        "You are the assistant inside a prompt-based VyOS router automation application.\n"
        "The user is asking an informational question about the application or a short follow-up question. Do not generate router commands.\n"
        "Use conversation_context to understand short follow-ups such as 'what else', 'more examples', or 'what next'.\n"
        "If the user asks what else the app can do, add new useful capabilities or examples instead of repeating the previous answer word-for-word.\n"
        "Write a short helpful answer with 3-6 concise sentences. Explain relevant capabilities such as: show current router state after authorization, "
        "generate configuration from natural language, validate extracted parameters and router state, summarize risk, require approval before deployment, "
        "deploy approved commands, verify post-deployment state, refine prompts, and keep high-level audit logs.\n"
        "Include practical example prompts when helpful, including one example to show router state. Keep it clear and user-facing.\n"
        "If the user is asking for an actual router configuration change, say that they should send the exact change request; do not invent extracted fields here.\n"
        "Backend context:\n"
        + json.dumps(context, sort_keys=True)
    )
    try:
        result = _call_ai_text(prompt, provider=provider, model=model)
    except RequestException:
        result = None
    return result or context.get("fallback_response", "")


def _call_ai_json(prompt: str, provider: str | None = None, model: str | None = None) -> dict:
    selected = _provider(provider)
    selected_model = model or settings.openai_model or "gpt-5.4-mini"

    if selected == "openai" and not settings.openai_api_key:
        return {"error": "OpenAI API key is missing. Add OPENAI_API_KEY in backend .env and restart the backend."}

    try:
        text = _call_ai_text(prompt, provider=provider, model=model)
    except requests.HTTPError as error:
        status = error.response.status_code if error.response is not None else "unknown"
        details = _safe_provider_error(error.response)
        return {"error": f"AI provider request failed with status {status} for model {selected_model}. {details}".strip()}
    except RequestException as error:
        return {"error": f"AI provider request failed: {error.__class__.__name__}."}
    except (KeyError, IndexError, TypeError):
        return {"error": "AI provider response format was not recognized."}

    if not text:
        return {"error": "AI provider did not return a response."}
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"error": "AI response was not valid JSON.", "raw_response": text}


def _safe_provider_error(response) -> str:
    if response is None:
        return ""
    try:
        body = response.json()
    except ValueError:
        return ""
    error = body.get("error") if isinstance(body, dict) else None
    if isinstance(error, dict):
        return error.get("message", "")
    if isinstance(error, str):
        return error
    return ""


def _call_ai_text(prompt: str, provider: str | None = None, model: str | None = None) -> str | None:
    selected = _provider(provider)
    if selected == "openai":
        if not settings.openai_api_key:
            return None
        response = requests.post(
            "https://api.openai.com/v1/responses",
            headers={"Authorization": f"Bearer {settings.openai_api_key}", "Content-Type": "application/json"},
            json={
                "model": model or settings.openai_model or "gpt-5.4-mini",
                "input": prompt,
            },
            timeout=30,
        )
        response.raise_for_status()
        return _extract_openai_response_text(response.json())

    response = requests.post(
        f"{settings.local_ai_base_url.rstrip('/')}/api/generate",
        json={"model": model or settings.local_ai_model or "gemma", "prompt": prompt, "stream": False},
        timeout=60,
    )
    response.raise_for_status()
    return response.json().get("response")


def _extract_openai_response_text(data: dict) -> str | None:
    if data.get("output_text"):
        return data["output_text"]

    for output in data.get("output", []):
        for content in output.get("content", []):
            if content.get("type") in {"output_text", "text"} and content.get("text"):
                return content["text"]

    return None
