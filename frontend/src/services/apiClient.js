const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "/api";

export async function apiRequest(path, options = {}, fallback = null) {
  try {
    const token = sessionStorage.getItem("access_token");
    const response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(options.headers || {})
      }
    });

    if (!response.ok) {
      if (response.status === 401 && token) {
        sessionStorage.removeItem("access_token");
        window.dispatchEvent(new Event("session-expired"));
      }
      let message = "Backend returned an error.";
      try {
        const errorData = await response.json();
        message = Array.isArray(errorData.detail) ? errorData.detail.map((item) => item.msg).join("; ") : errorData.detail || errorData.message || message;
      } catch { /* Response was not JSON. */ }
      return {
        error: true,
        status: response.status,
        message
      };
    }

    if (response.status === 204) {
      return fallback;
    }

    return await response.json();
  } catch (error) {
    console.error(`Cannot connect to backend endpoint ${path}:`, error);
    return {
      error: true,
      message: "Backend unavailable"
    };
  }
}

export function isApiError(result) {
  return Boolean(result?.error);
}

export function normalizeApiResult(result, errorDefaults = {}) {
  return isApiError(result) ? { ...errorDefaults, error: result.message } : result;
}
