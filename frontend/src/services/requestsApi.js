import { apiRequest } from "./apiClient.js";

export function listRequests(params = {}) {
  return apiRequest(`/requests?${new URLSearchParams(params)}`);
}

export const getRequest = (id) => apiRequest(`/requests/${id}`);
export const listAdministrators = () => apiRequest("/requests/administrators");
export const requestAction = (id, action, payload = {}) => apiRequest(`/requests/${id}/${action}`, {
  method: "POST",
  body: JSON.stringify(payload)
});
