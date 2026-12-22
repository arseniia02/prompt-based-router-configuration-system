def validate_intent_parameters(required_fields: list, parameters: dict) -> list[str]:
    """Return missing field names in policy order for the clarification prompt."""
    return [field for field in required_fields if not parameters.get(field)]


def validate_rendered_commands(commands: list[str]) -> list[str]:
    errors = []
    unresolved = [command for command in commands if "{" in command or "}" in command]
    if unresolved:
        errors.append("Generated commands contain unresolved template placeholders.")
    if commands and commands[0].strip() != "configure":
        errors.append("Generated command sequence should start with configure.")
    for required in ("commit", "save", "exit"):
        if required not in [command.strip() for command in commands]:
            errors.append(f"Generated command sequence is missing {required}.")
    return errors


def summarize_validation(errors: list[str]) -> str:
    return "Passed" if not errors else "Failed: " + "; ".join(errors)

