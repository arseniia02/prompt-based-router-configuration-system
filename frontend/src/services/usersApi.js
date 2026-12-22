import { apiRequest, normalizeApiResult } from "./apiClient.js";

export async function getUsers() {
  const result = await apiRequest("/users", {}, []);
  return normalizeApiResult(result);
}

export async function createUser(payload) {
  const result = await apiRequest(
    "/users",
    {
      method: "POST",
      body: JSON.stringify(payload)
    },
    null
  );
  return normalizeApiResult(result);
}

export async function resetUserPassword(userId, temporaryPassword) {
  const result = await apiRequest(`/users/${userId}/reset-password`, {
    method: "POST", body: JSON.stringify({temporary_password: temporaryPassword})
  }, null);
  return normalizeApiResult(result);
}

export function updatePrivilege(userId, privilegeLevel) {
  return apiRequest(`/users/${userId}/privilege`, {
    method: "PATCH", body: JSON.stringify({privilege_level: Number(privilegeLevel)})
  });
}
