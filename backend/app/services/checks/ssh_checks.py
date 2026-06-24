def ssh_service_enabled(state: dict, parameters: dict | None = None) -> dict:
    services = state.get("management_access_data", {}).get("services", {})
    enabled = bool(services.get("ssh") or services.get("sshd"))
    raw = "\n".join(str(value) for value in (state.get("raw_command_outputs") or {}).values()).lower()
    enabled = enabled or "service ssh" in raw or "\"ssh\"" in raw
    return {"passed": enabled, "message": "SSH service is enabled." if enabled else "SSH service is not enabled."}


def connection_metadata_present(router) -> dict:
    fields = ["management_ip", "ssh_port", "ssh_username", "credential_reference", "auth_method"]
    missing = [field for field in fields if not getattr(router, field, None)]
    return {"passed": not missing, "message": "Router SSH metadata is complete." if not missing else "Missing: " + ", ".join(missing)}
