import { apiRequest, normalizeApiResult } from "./apiClient.js";

export async function generateConfiguration(payload) {
  const result = await apiRequest(
    "/configuration/generate",
    {
      method: "POST",
      body: JSON.stringify(payload)
    },
    null
  );
  return normalizeApiResult(result);
}

export async function getConfigurationDomains() {
  const result = await apiRequest("/configuration/domains", {}, []);
  return normalizeApiResult(result);
}

export async function authorizeDeployment(payload) {
  const result = await apiRequest(
    "/configuration/authorize-deployment",
    {
      method: "POST",
      body: JSON.stringify(payload)
    },
    null
  );
  return normalizeApiResult(result);
}
