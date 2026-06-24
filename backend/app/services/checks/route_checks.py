def _raw_text(state: dict) -> str:
    return "\n".join(str(value) for value in (state.get("raw_command_outputs") or {}).values()).lower()


def static_route_absent(state: dict, parameters: dict) -> dict:
    destination = parameters.get("destination_cidr")
    routes = state.get("routing_data", {}).get("static_routes", [])
    exists = any(route.get("destination_cidr") == destination for route in routes if isinstance(route, dict))
    exists = exists or bool(destination and destination.lower() in _raw_text(state))
    return {"passed": not exists, "message": "Static route destination is available." if not exists else "Static route already exists."}


def static_route_present(state: dict, parameters: dict) -> dict:
    destination = parameters.get("destination_cidr")
    next_hop = parameters.get("next_hop")
    routes = state.get("routing_data", {}).get("static_routes", [])
    exists = any(
        route.get("destination_cidr") == destination and route.get("next_hop") == next_hop
        for route in routes
        if isinstance(route, dict)
    )
    raw = _raw_text(state)
    exists = exists or bool(destination and destination.lower() in raw and (not next_hop or next_hop.lower() in raw))
    return {"passed": exists, "message": "Expected static route is present." if exists else "Expected static route is missing."}


def static_route_exists_before_delete(state: dict, parameters: dict) -> dict:
    destination = parameters.get("destination_cidr") or "0.0.0.0/0"
    routes = state.get("routing_data", {}).get("static_routes", [])
    default_route = state.get("routing_data", {}).get("default_route")
    exists = any(route.get("destination_cidr") == destination for route in routes if isinstance(route, dict))
    if destination == "0.0.0.0/0" and default_route:
        exists = True
    exists = exists or bool(destination and destination.lower() in _raw_text(state))
    return {"passed": exists, "message": "Route exists and can be deleted." if exists else "Route is missing; delete cannot proceed."}


def default_route_exists_before_delete(state: dict, parameters: dict) -> dict:
    return static_route_exists_before_delete(state, {"destination_cidr": "0.0.0.0/0", **parameters})
