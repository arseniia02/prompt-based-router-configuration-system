from ..utils.secrets import resolve_router_secret
from ..utils.ssh_client import SSHResult, run_configuration_commands, run_show_commands
from .checks.dhcp_checks import DHCP_DELETIONS, DHCP_QUERY, check_dhcp_deletion, dhcp_removal_plan
from .checks.route_checks import WAN_REMOVE, wan_removal_commands
from .checks.vlan_checks import VIF_QUERY, gateway_delete_command, vlan_gateway_change, unsafe_vlan_removal
from .ai_service import enhance_post_deployment_explanation_with_ai
from .router_state_service import (
    collect_and_store_state,
    command_details_for_codes,
    verification_outputs,
)
from .verification_service import find_verification_requirement, verify_post_deployment
from .audit_service import create_audit_log


def deploy_configuration_to_router(
    db,
    *,
    router,
    generated_commands: list[str],
    template_code: str,
    intent_type: str,
    policy_code: str | None,
    rendered_parameters: dict,
    verification_command_codes: list[str],
    ai_provider: str | None = None,
    ai_model: str | None = None,
    user_id=None,
    request_id=None,
) -> dict:
    secret = resolve_router_secret(router.credential_reference)
    if not secret:
        create_audit_log(
            db,
            event_type="deployment_failed",
            event_category="deployment",
            event_status="failed",
            event_summary=f"Deployment did not start for {router.router_code}; router secret is missing.",
            router_id=router.router_id,
            user_id=user_id,
            request_id=request_id,
            event_details={"intent_type": intent_type, "template_code": template_code},
        )
        return {
            "deployment_status": "failed",
            "verification_status": "not_started",
            "checked_state_sections": [],
            "verification_summary": f"Credential reference {router.credential_reference} is not configured in backend .env.",
            "final_explanation": "Deployment did not start because the backend could not resolve the router SSH secret.",
            "deployment_command_outputs": {},
            "verification_commands": [],
            "verification_command_outputs": {},
        }
    connection = (str(router.management_ip), router.ssh_port, router.ssh_username, secret)
    # Saved approvals may predate the preview guard.
    warning = unsafe_vlan_removal(intent_type)
    ssh_result = SSHResult(False, {}, warning) if warning else None
    if intent_type == WAN_REMOVE and (
        not rendered_parameters.get("isp_gateway") or generated_commands != wan_removal_commands(rendered_parameters)
    ):
        ssh_result = SSHResult(False, {}, "WAN removal must target one gateway. Generate a new preview.")
    if intent_type == "change_vlan_gateway_ip":
        current = run_show_commands(*connection, ["show interfaces", VIF_QUERY])
        check = vlan_gateway_change({"raw_command_outputs": current.outputs}, rendered_parameters,
                                    precheck=True, endpoint=(None, router.ssh_port, str(router.management_ip)))
        old = check.get("details", {}).get("previous_gateway")
        if not current.ok or not old or old != rendered_parameters.get("previous_gateway") or (
            gateway_delete_command(rendered_parameters, old) not in generated_commands
        ):
            ssh_result = SSHResult(False, {}, "VLAN gateway state changed or could not be confirmed. Generate a new preview.")
    if intent_type == "remove_dhcp_subnet" or intent_type in DHCP_DELETIONS:
        current = run_show_commands(*connection, [DHCP_QUERY])
        try:
            if not current.ok:
                raise ValueError(current.message)
            if intent_type in DHCP_DELETIONS:
                check = check_dhcp_deletion({"raw_command_outputs": current.outputs}, rendered_parameters, intent_type, precheck=True)
                if not check["passed"]:
                    raise ValueError(check["message"])
                command = check["details"]["command"]
            else:
                command, _ = dhcp_removal_plan(current.outputs.get(DHCP_QUERY), rendered_parameters)
            if generated_commands != ["configure", command, "commit", "save", "exit"]:
                raise ValueError("DHCP deletion scope changed. Generate and review a new preview.")
        except ValueError as error:
            ssh_result = SSHResult(False, {}, str(error))
    if ssh_result is None:
        ssh_result = run_configuration_commands(*connection, generated_commands)
    if not ssh_result.ok:
        create_audit_log(
            db,
            event_type="deployment_failed",
            event_category="deployment",
            event_status="failed",
            event_summary=f"Deployment failed for {router.router_code}.",
            router_id=router.router_id,
            user_id=user_id,
            request_id=request_id,
            event_details={
                "intent_type": intent_type,
                "template_code": template_code,
                "message": ssh_result.message,
            },
        )
        return {
            "deployment_status": "failed",
            "verification_status": "not_started",
            "checked_state_sections": [],
            "verification_summary": ssh_result.message,
            "final_explanation": "Deployment failed before post-deployment verification.",
            "deployment_command_outputs": ssh_result.outputs,
            "deployment_session_output": ssh_result.outputs.get("__full_session__", ""),
            "verification_commands": [],
            "verification_command_outputs": {},
        }

    post_state = collect_and_store_state(
        db,
        router=router,
        collection_phase="post_deployment",
        command_codes=verification_command_codes,
        ai_provider=ai_provider,
        ai_model=ai_model,
        related_intent_type=intent_type,
        related_policy_code=policy_code,
        related_template_code=template_code,
    )
    visible_outputs = verification_outputs(post_state.raw_command_outputs)
    user_visible_verification_commands = list(visible_outputs)
    user_visible_verification_command_details = [
        detail for detail in command_details_for_codes(db, verification_command_codes)
        if detail["command_text"] in visible_outputs
    ]
    requirement = find_verification_requirement(db, template_code, intent_type)
    if post_state.collection_status != "successful":
        verification = {"status": "failed", "summary": "Post-deployment state collection failed. Check the router before retrying."}
    else:
        verification = verify_post_deployment(requirement, post_state, rendered_parameters, generated_commands)
    verified = verification["status"] == "passed"
    deployment_status = "successful" if verified else "unverified"
    verification_details = verification.get("verification_details", {})
    post_state_evidence = {
        "router_status": post_state.router_status,
        "ai_extraction_status": post_state.ai_extraction_status,
        "ai_extraction_notes": post_state.ai_extraction_notes if post_state.ai_extraction_status == "not_available" else None,
        "state_summary": post_state.state_summary,
        "expected_values": verification_details.get("checked_values", []),
        "matched_values": verification_details.get("matched_values", []),
        "expected_post_state": verification_details.get("expected_post_state"),
        "logic_type": verification_details.get("logic_type"),
    }
    explanation_context = {
        "deployment_status": deployment_status,
        "deployment_command_outputs": ssh_result.outputs,
        "verification_status": verification["status"],
        "verification_summary": verification.get("summary"),
        "checked_state_sections": verification.get("checked_state_sections", []),
        "verification_logic_type": verification.get("verification_logic_type"),
        "verification_command_codes": verification_command_codes,
        "verification_commands": list(post_state.raw_command_outputs or {}),
        "verification_command_outputs": post_state.raw_command_outputs or {},
        "deployment_session_output": ssh_result.outputs.get("__full_session__", ""),
        "rendered_parameters": rendered_parameters,
        "intent_type": intent_type,
        "template_code": template_code,
        "router_status": post_state.router_status,
        "ai_extraction_status": post_state.ai_extraction_status,
        "state_summary": post_state.state_summary,
        "post_state_evidence": post_state_evidence,
        "fallback_explanation": (
            f"Deployment completed successfully. Post-deployment verification ran "
            f"{', '.join(user_visible_verification_commands) if user_visible_verification_commands else 'the configured verification commands'} "
            f"and checked {', '.join(verification.get('checked_state_sections', [])) or 'the configured state sections'}. "
            f"Result: {verification.get('summary') or verification['status']}."
        ),
    }
    final_explanation = enhance_post_deployment_explanation_with_ai(
        explanation_context,
        ai_provider,
        ai_model,
    ) if verified else "SSH execution finished, but the change was not verified. Inspect the router before retrying."
    create_audit_log(
        db,
        event_type="deployment_completed",
        event_category="deployment",
        event_status="success" if verified else "warning",
        event_summary=f"Deployment {deployment_status} for {router.router_code}.",
        router_id=router.router_id,
        user_id=user_id,
        request_id=request_id,
        event_details={
            "intent_type": intent_type,
            "template_code": template_code,
            "verification_status": verification["status"],
            "post_state_id": str(post_state.state_id),
        },
    )
    create_audit_log(
        db,
        event_type="verification_completed",
        event_category="verification",
        event_status="success" if verification["status"] == "passed" else "failed",
        event_summary=f"Post-deployment verification {verification['status']} for {router.router_code}.",
        router_id=router.router_id,
        user_id=user_id,
        request_id=request_id,
        event_details={
            "intent_type": intent_type,
            "template_code": template_code,
            "verification_logic_type": verification.get("verification_logic_type"),
            "checked_state_sections": verification.get("checked_state_sections", []),
        },
    )
    return {
        "deployment_status": deployment_status,
        "verification_status": verification["status"],
        "checked_state_sections": verification.get("checked_state_sections", []),
        "verification_summary": verification.get("summary"),
        "verification_logic_type": verification.get("verification_logic_type"),
        "verification_details": verification_details,
        "post_state_evidence": post_state_evidence,
        "deployment_command_outputs": ssh_result.outputs,
        "deployment_session_output": ssh_result.outputs.get("__full_session__", ""),
        "verification_command_codes": verification_command_codes,
        "verification_commands": user_visible_verification_commands,
        "verification_command_details": user_visible_verification_command_details,
        "verification_command_outputs": visible_outputs,
        "final_explanation": final_explanation,
    }
