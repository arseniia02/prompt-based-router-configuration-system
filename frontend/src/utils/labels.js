const labelMap = {
  router_code: "Router Code",
  router_name: "Router Name",
  management_ip: "Management IP",
  ssh_username: "SSH Username",
  credential_reference: "Credential Reference",
  credential_storage_type: "Credential Storage Type",
  connection_status: "Connection Status",
  risk_base_level: "Risk Level",
  auth_method: "Authentication Method",
  collection_phase: "State Collection Phase"
};

export function readableLabel(key) {
  return labelMap[key] || key.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}
