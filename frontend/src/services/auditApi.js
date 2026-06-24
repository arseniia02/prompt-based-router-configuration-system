import { apiRequest, isApiError } from "./apiClient.js";

export async function getAuditLogs(filters = {}) {
  // TODO: connect to backend audit log listing endpoint.
  const params = new URLSearchParams(filters);
  const suffix = params.toString() ? `?${params.toString()}` : "";
  const result = await apiRequest(`/audit-logs${suffix}`, {}, []);
  return isApiError(result) ? { error: result.message } : result;
}
