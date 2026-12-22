import { apiRequest, normalizeApiResult } from "./apiClient.js";

export async function getAiProviders() {
  const result = await apiRequest("/ai/providers", {}, { providers: [] });
  return normalizeApiResult(result, { providers: [] });
}
