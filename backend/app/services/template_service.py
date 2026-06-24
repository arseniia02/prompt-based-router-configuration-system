import re

from sqlalchemy.orm import Session

from ..models.configuration_template import ConfigurationTemplate


PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")


def get_template_by_code(db: Session, template_code: str | None) -> ConfigurationTemplate | None:
    if not template_code:
        return None
    return (
        db.query(ConfigurationTemplate)
        .filter(ConfigurationTemplate.template_code == template_code, ConfigurationTemplate.is_active.is_(True))
        .first()
    )


def render_template_commands(template: ConfigurationTemplate, parameters: dict) -> list[str]:
    raw_lines = template.template_content or []
    if isinstance(raw_lines, dict):
        raw_lines = raw_lines.get("commands", [])
    commands: list[str] = []
    for line in raw_lines:
        if str(line).strip().lower() == "commit":
            commands.extend(_render_repeatable_blocks(template.repeatable_blocks or [], parameters))
        rendered = str(line)
        for name in PLACEHOLDER_RE.findall(rendered):
            rendered = rendered.replace("{" + name + "}", str(parameters.get(name, "{" + name + "}")))
        commands.append(rendered)
    return commands


def _render_repeatable_blocks(blocks: list, parameters: dict) -> list[str]:
    commands: list[str] = []
    for block in blocks:
        if not isinstance(block, dict):
            continue
        item_parameter = block.get("item_parameter")
        items = parameters.get(item_parameter, []) if item_parameter else []
        if not isinstance(items, list):
            items = [items]
        for item in items:
            item_parameters = _item_parameters(item_parameter, item, parameters)
            for line in block.get("commands", []):
                rendered = str(line)
                for name in PLACEHOLDER_RE.findall(rendered):
                    rendered = rendered.replace("{" + name + "}", str(item_parameters.get(name, "{" + name + "}")))
                commands.append(rendered)
    return commands


def _item_parameters(item_parameter: str | None, item, base_parameters: dict) -> dict:
    values = dict(base_parameters)
    if isinstance(item, dict):
        values.update(item)
        return values
    if item_parameter:
        values[item_parameter] = item
        singular_name = item_parameter[:-1] if item_parameter.endswith("s") else item_parameter
        values.setdefault(singular_name, item)
    return values
