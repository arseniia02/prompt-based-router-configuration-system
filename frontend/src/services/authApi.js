import { apiRequest, isApiError } from "./apiClient.js";

export async function checkInitialAdminExists() {
  // TODO: connect to backend endpoint that returns whether an ADMIN account exists.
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
  // TODO: connect to backend login endpoint.
  const result = await apiRequest(
    "/auth/login",
    {
      method: "POST",
      body: JSON.stringify(credentials)
    },
    null
  );

  if (isApiError(result)) {
    return { error: true, message: "Cannot connect to backend. Please start the backend server and try again." };
  }

  return result;
}

export async function createInitialAdmin(payload) {
  // TODO: connect to backend first-admin setup endpoint.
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
  // TODO: connect to backend current-user/session endpoint.
  const result = await apiRequest("/auth/me", {}, null);
  return isApiError(result) ? null : result;
}
