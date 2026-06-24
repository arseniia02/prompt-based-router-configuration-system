import { apiRequest, isApiError } from "./apiClient.js";

export async function getUsers() {
  // TODO: connect to backend user listing endpoint.
  const result = await apiRequest("/users", {}, []);
  return isApiError(result) ? { error: result.message } : result;
}

export async function createUser(payload) {
  // TODO: connect to backend administrator user creation endpoint.
  const result = await apiRequest(
    "/users",
    {
      method: "POST",
      body: JSON.stringify(payload)
    },
    null
  );
  return isApiError(result) ? { error: result.message } : result;
}

export async function resetUserPassword(userId) {
  // TODO: connect to backend password reset endpoint.
  const result = await apiRequest(`/users/${userId}/reset-password`, { method: "POST" }, null);
  return isApiError(result) ? { error: result.message } : result;
}
