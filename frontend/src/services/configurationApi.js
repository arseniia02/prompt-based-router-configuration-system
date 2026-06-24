import { apiRequest, isApiError } from "./apiClient.js";

export async function generateConfiguration(payload) {
  // TODO: connect to backend intent extraction, policy selection, validation, and template rendering endpoint.
  const result = await apiRequest(
    "/configuration/generate",
    {
      method: "POST",
      body: JSON.stringify(payload)
    },
    null
  );
  return isApiError(result) ? { error: result.message } : result;
}

export async function getConfigurationDomains() {
  const result = await apiRequest("/configuration/domains", {}, []);
  return isApiError(result) ? { error: result.message } : result;
}

export async function authorizeDeployment(payload) {
  // TODO: connect to backend deployment authorization endpoint.
  const result = await apiRequest(
    "/configuration/authorize-deployment",
    {
      method: "POST",
      body: JSON.stringify(payload)
    },
    null
  );
  return isApiError(result) ? { error: result.message } : result;
}

export async function authorizeAndDeploy(payload) {
  return authorizeDeployment(payload);
}
