import { apiRequest, normalizeApiResult } from "./apiClient.js";

export async function getDashboardSummary() {
  const result = await apiRequest("/dashboard/summary", {}, null);
  return normalizeApiResult(result);
}
