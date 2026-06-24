import { apiRequest, isApiError } from "./apiClient.js";

export async function getDashboardSummary() {
  const result = await apiRequest("/dashboard/summary", {}, null);
  return isApiError(result) ? { error: result.message } : result;
}
