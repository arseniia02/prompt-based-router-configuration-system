import { apiRequest, normalizeApiResult } from "./apiClient.js";

export async function getAuditLogs(filters = {}) {
  const params = new URLSearchParams(filters);
  const suffix = params.toString() ? `?${params.toString()}` : "";
  const result = await apiRequest(`/audit-logs${suffix}`, {}, []);
  return normalizeApiResult(result);
}
