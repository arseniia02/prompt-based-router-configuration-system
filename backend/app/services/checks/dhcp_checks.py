def _raw_text(state: dict) -> str:
    return "\n".join(str(value) for value in (state.get("raw_command_outputs") or {}).values()).lower()


def dhcp_pool_absent(state: dict, parameters: dict) -> dict:
    pool_name = parameters.get("pool_name")
    pools = state.get("services_data", {}).get("dhcp_pools", [])
    exists = any(pool.get("pool_name") == pool_name for pool in pools if isinstance(pool, dict))
    exists = exists or bool(pool_name and str(pool_name).lower() in _raw_text(state))
    return {"passed": not exists, "message": "DHCP pool name is available." if not exists else "DHCP pool already exists."}


def dhcp_pool_present(state: dict, parameters: dict) -> dict:
    pool_name = parameters.get("pool_name")
    pools = state.get("services_data", {}).get("dhcp_pools", [])
    exists = any(pool.get("pool_name") == pool_name for pool in pools if isinstance(pool, dict))
    exists = exists or bool(pool_name and str(pool_name).lower() in _raw_text(state))
    return {"passed": exists, "message": "Expected DHCP pool is present." if exists else "Expected DHCP pool is missing."}


def dhcp_object_exists_before_delete(state: dict, parameters: dict) -> dict:
    names = {
        parameters.get("pool_name"),
        parameters.get("dhcp_network_name"),
        parameters.get("vlan_dhcp_name"),
        parameters.get("shared_network_name"),
    }
    subnets = {
        parameters.get("network_cidr"),
        parameters.get("lan_network_cidr"),
        parameters.get("vlan_network_cidr"),
    }
    pools = state.get("services_data", {}).get("dhcp_pools", [])
    dhcp_servers = state.get("services_data", {}).get("dhcp_servers", [])
    candidates = [item for item in pools + dhcp_servers if isinstance(item, dict)]
    exists = any(
        item.get("pool_name") in names
        or item.get("shared_network_name") in names
        or item.get("network_name") in names
        or item.get("subnet_cidr") in subnets
        or item.get("network_cidr") in subnets
        for item in candidates
    )
    raw = _raw_text(state)
    exists = exists or any(value and str(value).lower() in raw for value in names | subnets)
    return {"passed": exists, "message": "DHCP object exists and can be deleted." if exists else "DHCP object is missing; delete cannot proceed."}


def dhcp_object_absent(state: dict, parameters: dict) -> dict:
    result = dhcp_object_exists_before_delete(state, parameters)
    return {
        "passed": not result.get("passed"),
        "message": "DHCP object is absent." if not result.get("passed") else "DHCP object still exists.",
    }
