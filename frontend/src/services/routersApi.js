import { apiRequest, isApiError } from "./apiClient.js";

export async function getRouters() {
  // TODO: connect to backend router connection listing endpoint.
  const result = await apiRequest("/routers", {}, []);
  return isApiError(result) ? { error: result.message } : result;
}

export async function saveRouter(payload) {
  // TODO: connect to backend router connection create/update endpoint.
  if (payload.router_id) {
    return updateRouter(payload.router_id, payload);
  }
  const result = await apiRequest(
    "/routers",
    {
      method: "POST",
      body: JSON.stringify(payload)
    },
    null
  );
  return isApiError(result) ? { error: result.message } : result;
}

export async function createRouter(payload) {
  return saveRouter(payload);
}

export async function updateRouter(routerId, payload) {
  const result = await apiRequest(
    `/routers/${routerId}`,
    {
      method: "PUT",
      body: JSON.stringify(payload)
    },
    null
  );
  return isApiError(result) ? { error: result.message } : result;
}

export async function testRouterConnection(routerId, payload = {}) {
  // TODO: connect to backend SSH connection test endpoint.
  const result = await apiRequest(
    `/routers/${routerId}/test-connection`,
    {
      method: "POST",
      body: JSON.stringify(payload)
    },
    null
  );
  return isApiError(result) ? { error: result.message } : result;
}

export async function getActiveRouter() {
  // TODO: connect to backend active-router endpoint for the current session/user.
  const result = await apiRequest("/routers/active", {}, null);
  return isApiError(result) ? { error: result.message } : result;
}

export async function getAvailableRouters() {
  const result = await apiRequest("/routers/available", {}, []);
  return isApiError(result) ? { error: result.message } : result;
}

export async function collectBaselineState(routerId) {
  const result = await apiRequest(`/routers/${routerId}/collect-baseline`, { method: "POST" }, null);
  return isApiError(result) ? { error: result.message } : result;
}
