import { apiRequest, isApiError } from "./apiClient.js";

export async function checkInitialAdminExists() {
  const result = await apiRequest("/auth/initial-admin-exists", {}, null);

  if (isApiError(result)) {
    console.error("Cannot check initial admin status:", result.message);
    return null;
  }

  if (typeof result?.adminExists === "boolean") {
    return result.adminExists;
  }

  return null;
}

export async function login(credentials) {
  const result = await apiRequest(
    "/auth/login",
    {
      method: "POST",
      body: JSON.stringify(credentials)
    },
    null
  );

  if (isApiError(result)) {
    return result;
  }

  if (result?.access_token) sessionStorage.setItem("access_token", result.access_token);
  return result;
}

export async function logout() {
  try {
    await apiRequest("/auth/logout", { method: "POST" });
  } finally {
    sessionStorage.removeItem("access_token");
  }
}

export async function createInitialAdmin(payload) {
  const result = await apiRequest(
    "/auth/initial-admin",
    {
      method: "POST",
      body: JSON.stringify(payload)
    },
    null
  );

  if (isApiError(result)) {
    return { error: true, message: result.message || "Cannot create administrator account." };
  }

  return result;
}

export async function getCurrentUser() {
  const result = await apiRequest("/auth/me", {}, null);
  return isApiError(result) ? null : result;
}

export function saveProfile(profile) {
  return apiRequest("/auth/me", {method: "PATCH", body: JSON.stringify(profile)});
}

export function changePassword(current_password, new_password) {
  return apiRequest("/auth/me/password", {method: "POST", body: JSON.stringify({current_password, new_password})});
}
