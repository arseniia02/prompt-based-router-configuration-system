import { apiRequest, isApiError } from "./apiClient.js";

export async function getAiProviders() {
  const result = await apiRequest("/ai/providers", {}, { providers: [] });
  return isApiError(result) ? { error: result.message, providers: [] } : result;
}
