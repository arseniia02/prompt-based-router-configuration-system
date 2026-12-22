import { apiRequest, normalizeApiResult } from "./apiClient.js";

export async function getRouters() {
  const result = await apiRequest("/routers", {}, []);
  return normalizeApiResult(result);
}

export async function saveRouter(payload) {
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
  return normalizeApiResult(result);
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
  return normalizeApiResult(result);
}

export async function testRouterConnection(routerId, payload = {}) {
  const result = await apiRequest(
    `/routers/${routerId}/test-connection`,
    {
      method: "POST",
      body: JSON.stringify(payload)
    },
    null
  );
  return normalizeApiResult(result);
}

export async function getActiveRouter() {
  const result = await apiRequest("/routers/active", {}, null);
  return normalizeApiResult(result);
}

export async function getAvailableRouters() {
  const result = await apiRequest("/routers/available", {}, []);
  return normalizeApiResult(result);
}
