import { useEffect, useState } from "react";
import { getRouters, saveRouter, testRouterConnection } from "../../services/routersApi.js";
import { InfoCard } from "../../components/cards/InfoCard.jsx";
import { StatusBadge } from "../../components/cards/StatusBadge.jsx";
import { DataTable } from "../../components/tables/DataTable.jsx";
import { TextField } from "../../components/forms/TextField.jsx";
import { SelectField } from "../../components/forms/SelectField.jsx";
import { displayValue } from "../../utils/formatters.js";
import { requestTime } from "../RequestViews.jsx";

const emptyRouter = {
  router_code: "",
  router_name: "",
  hostname: "",
  management_ip: "",
  vendor: "",
  router_model: "",
  connection_method: "SSH",
  ssh_port: "22",
  ssh_username: "",
  auth_method: "password",
  credential_reference: "",
  credential_storage_type: "environment_reference",
  administrative_status: "active",
  secret: ""
};

export function RouterConnectionsPage() {
  const [routers, setRouters] = useState([]);
  const [form, setForm] = useState(emptyRouter);
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [testingRouterId, setTestingRouterId] = useState(null);
  const [testNotice, setTestNotice] = useState("");

  useEffect(() => {
    getRouters().then((result) => {
      if (result?.error) {
        setLoadError("Cannot load data because backend is unavailable.");
        setRouters([]);
      } else {
        setRouters(Array.isArray(result) ? result : []);
      }
    }).finally(() => setLoading(false));
  }, []);

  async function loadRouters() {
    setLoading(true);
    const result = await getRouters();
    if (result?.error) {
      setLoadError("Cannot load data because backend is unavailable.");
      setRouters([]);
    } else {
      setLoadError("");
      setRouters(Array.isArray(result) ? result : []);
    }
    setLoading(false);
  }

  function update(field, value) {
    setForm({ ...form, [field]: value });
  }

  async function submit(event) {
    event.preventDefault();
    const { secret, ...databaseFields } = form;
    const result = await saveRouter({ ...databaseFields, secret_value: secret || undefined });
    if (result?.error || !result) {
      setNotice("Cannot save router because backend is unavailable.");
      return;
    }
    setForm({ ...form, ...result, secret: "" });
    await loadRouters();
    setNotice(secret ? "Router saved. Secret was sent to backend and stored as an environment reference." : "Router saved.");
  }

  async function runConnectionTest(router) {
    if (testingRouterId) return;
    setTestingRouterId(router.router_id);
    setTestNotice(`Testing ${router.router_code}…`);
    try {
      const result = await testRouterConnection(router.router_id);
      const message = result?.message || result?.error || "No connection test result was returned.";
      setTestNotice(`${router.router_code}: ${message}`);
      await loadRouters();
    } finally {
      setTestingRouterId(null);
    }
  }

  return (
    <div className="grid gap-5">
      <header>
        <h1 className="page-title">Router Connection Management</h1>
        <p className="page-note">Configure SSH connection metadata. Real passwords or private keys are not displayed or stored in SQL.</p>
      </header>
      <InfoCard title="Configured Routers">
        {loading && <div className="empty-state">Loading routers...</div>}
        {!loading && loadError && <div className="empty-state">{loadError}</div>}
        {!loading && !loadError && (
          <DataTable
            rows={routers}
            emptyMessage="No routers configured yet."
            columns={[
              { header: "Router Code", render: (row) => displayValue(row.router_code) },
              { header: "Router Name", render: (row) => displayValue(row.router_name) },
              { header: "Management IP", render: (row) => displayValue(row.management_ip) },
              { header: "Vendor", render: (row) => displayValue(row.vendor) },
              { header: "Connection Status", render: (row) => <StatusBadge label={displayValue(row.connection_status, "Unknown")} tone={row.connection_status === "reachable" ? "reachable" : "neutral"} /> },
              { header: "Last Connection Test", render: (row) => requestTime(row.last_connection_test) },
              { header: "Actions", render: (row) => (
                <div className="flex flex-wrap gap-2">
                  <button className="btn min-h-8 px-2" type="button" onClick={() => {
                    setForm({ ...emptyRouter, ...row, secret: "" });
                    setNotice("");
                  }}>
                    Edit
                  </button>
                  <button className="btn min-h-8 px-2" type="button" disabled={Boolean(testingRouterId)}
                    aria-label={`Test connection for ${row.router_code}`} onClick={() => runConnectionTest(row)}>
                    {testingRouterId === row.router_id ? "Testing…" : "Test Connection"}
                  </button>
                </div>
              ) }
            ]}
          />
        )}
        {testNotice && <p className="mt-4 text-sm text-slate-600" role="status">{testNotice}</p>}
      </InfoCard>
      <InfoCard title="Router Form">
        <form className="grid gap-4 md:grid-cols-2" onSubmit={submit}>
          <TextField label="Router Code" value={form.router_code} onChange={(value) => update("router_code", value)} />
          <TextField label="Router Name" value={form.router_name} onChange={(value) => update("router_name", value)} />
          <TextField label="Hostname" value={form.hostname} onChange={(value) => update("hostname", value)} />
          <TextField label="Management IP" value={form.management_ip} onChange={(value) => update("management_ip", value)} />
          <TextField label="Vendor" value={form.vendor} onChange={(value) => update("vendor", value)} />
          <TextField label="Router Model" value={form.router_model} onChange={(value) => update("router_model", value)} />
          <SelectField label="Connection Method" value={form.connection_method} onChange={(value) => update("connection_method", value)} options={[{ value: "SSH", label: "SSH" }]} />
          <TextField label="SSH Port" value={form.ssh_port} onChange={(value) => update("ssh_port", value)} />
          <TextField label="SSH Username" value={form.ssh_username} onChange={(value) => update("ssh_username", value)} />
          <SelectField label="Authentication Method" value={form.auth_method} onChange={(value) => update("auth_method", value)} options={[{ value: "password", label: "Password" }, { value: "ssh_key", label: "SSH Key" }]} />
          <TextField label="Credential Reference" value={form.credential_reference} onChange={(value) => update("credential_reference", value)} />
          <SelectField label="Credential Storage Type" value={form.credential_storage_type} onChange={(value) => update("credential_storage_type", value)} options={[{ value: "environment_reference", label: "Environment Reference" }, { value: "secret_manager_reference", label: "Secret Manager Reference" }, { value: "encrypted_local_secret", label: "Encrypted Local Secret" }]} />
          <TextField label="Password or SSH Key Secret" type="password" value={form.secret} onChange={(value) => update("secret", value)} placeholder="Sent to backend only" />
          <SelectField label="Administrative Status" value={form.administrative_status} onChange={(value) => update("administrative_status", value)} options={[{ value: "active", label: "Active" }, { value: "disabled", label: "Disabled" }]} />
          <div className="flex gap-3 md:col-span-2">
            <button className="btn btn-primary" type="submit" disabled={Boolean(testingRouterId)}>Save Router</button>
            <button className="btn btn-danger" type="button">Disable Router</button>
          </div>
        </form>
        {notice && <p className="mt-4 text-sm text-slate-600">{notice}</p>}
      </InfoCard>
    </div>
  );
}
