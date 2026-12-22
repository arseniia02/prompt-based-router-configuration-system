import { useEffect, useState } from "react";
import { getAuditLogs } from "../../services/auditApi.js";
import { InfoCard } from "../../components/cards/InfoCard.jsx";
import { DataTable } from "../../components/tables/DataTable.jsx";
import { TextField } from "../../components/forms/TextField.jsx";
import { SelectField } from "../../components/forms/SelectField.jsx";
import { displayValue } from "../../utils/formatters.js";
import { RequestBadge, statusLabel } from "../RequestViews.jsx";

const eventTypes = [
  ["authentication", "Authentication"], ["user_management", "User Management"], ["router_connection", "Router Management"],
  ["configuration", "Configuration Generation"], ["validation", "Configuration Validation"], ["risk_assessment", "Risk Assessment"],
  ["approval_requested", "Approval Request"], ["approval_decision", "Approval Decision"],
  ["deployment", "Configuration Deployment"], ["verification", "Configuration Verification"]
];
const eventLabels = {login_success: "Login", login_failed: "Login", approval_cancelled: "Approval Canceled"};
const categoryLabels = {router_connection: "Router Management", risk_assessment: "Risk Assessment", user_management: "User Management"};
const utcClock = new Intl.DateTimeFormat("en-US", {year: "numeric", month: "numeric", day: "numeric", hour: "numeric", minute: "2-digit", second: "2-digit", timeZone: "UTC"});

export function AuditLogsPage() {
  const [logs, setLogs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [filters, setFilters] = useState({user: "", router_code: "", event_type: "", status: "", day: ""});
  const [offset, setOffset] = useState(0);

  useEffect(() => {
    let active = true;
    const timer = setTimeout(async () => {
      const params = Object.fromEntries(Object.entries(filters).filter(([, value]) => value.trim()));
      const result = await getAuditLogs({...params, offset});
      if (!active) return;
      setLoadError(result?.error || "");
      setLogs(Array.isArray(result) ? result : []);
      setLoading(false);
    }, 200);
    return () => { active = false; clearTimeout(timer); };
  }, [filters, offset]);

  function filter(key, value) {
    setLoading(true);
    setOffset(0);
    setFilters((previous) => ({...previous, [key]: value}));
  }

  return (
    <div className="grid gap-5">
      <header>
        <h1 className="page-title">Audit Logs</h1>
        <p className="page-note">Display high-level authentication, generation, validation, approval, deployment, and verification events returned by backend.</p>
      </header>
      <InfoCard title="Filters">
        <div className="grid gap-4 md:grid-cols-5">
          <TextField label="User" placeholder="Search user" value={filters.user} onChange={(value) => filter("user", value)} />
          <TextField label="Router" placeholder="Router code" value={filters.router_code} onChange={(value) => filter("router_code", value)} />
          <SelectField label="Event Type" value={filters.event_type} onChange={(value) => filter("event_type", value)}
            options={[{ value: "", label: "All Types" }, ...eventTypes.map(([value, label]) => ({value, label}))]} />
          <SelectField label="Status" value={filters.status} onChange={(value) => filter("status", value)}
            options={[{ value: "", label: "All Statuses" }, ...["success", "failed", "warning", "pending", "rejected"].map((value) => ({value, label: statusLabel(value)}))]} />
          <TextField label="Date (UTC)" type="date" value={filters.day} onChange={(value) => filter("day", value)} />
        </div>
      </InfoCard>
      <InfoCard title="Audit Records">
        {loading && <div className="empty-state">Loading audit events...</div>}
        {!loading && loadError && <div className="empty-state">{loadError}</div>}
        {!loading && !loadError && (
          <div className="audit-table"><DataTable
            rows={logs}
            emptyMessage="No audit events recorded yet."
            columns={[
              { header: "Time", render: (row) => <span className="whitespace-nowrap">{row.created_at ? utcClock.format(new Date(row.created_at)) : "Not set"}</span> },
              { header: "User", render: (row) => displayValue(row.username || row.event_details?.username_or_email || row.user_id, "-") },
              { header: "Router", render: (row) => displayValue(row.router_code || row.router_id, "-") },
              { header: "Event Type", render: (row) => eventLabels[row.event_type] || statusLabel(row.event_type) },
              { header: "Category", render: (row) => categoryLabels[row.event_category] || statusLabel(row.event_category) },
              { header: "Status", render: (row) => <RequestBadge value={row.event_status} /> },
              { header: "Summary", render: (row) => displayValue(row.event_summary) },
              { header: "Details", render: (row) => <details><summary className="cursor-pointer whitespace-nowrap text-primary">Technical details</summary>
                <pre className="mt-2 whitespace-pre-wrap break-all text-xs">{JSON.stringify({ ...row.event_details, ...(row.request_id ? {request_id: row.request_id} : {})}, null, 2)}</pre></details> }
            ]}
          /></div>
        )}
        {!loading && !loadError && (offset > 0 || logs.length === 100) && <div className="mt-3 flex gap-2">
          <button className="btn" disabled={!offset} onClick={() => {setLoading(true); setOffset(offset - 100);}}>Previous</button>
          <button className="btn" disabled={logs.length < 100} onClick={() => {setLoading(true); setOffset(offset + 100);}}>Next</button>
        </div>}
      </InfoCard>
    </div>
  );
}
