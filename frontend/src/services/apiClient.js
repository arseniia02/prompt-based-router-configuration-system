const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "/api";

export async function apiRequest(path, options = {}, fallback = null) {
  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      headers: {
        "Content-Type": "application/json",
        ...(options.headers || {})
      },
      ...options
    });

    if (!response.ok) {
      let message = "Backend returned an error.";
      try {
        const errorData = await response.json();
        message = errorData.detail || errorData.message || message;
      } catch {
        message = await response.text() || message;
      }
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
