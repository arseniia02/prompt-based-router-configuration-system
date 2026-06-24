import { useEffect, useState } from "react";
import { getAuditLogs } from "../../services/auditApi.js";
import { InfoCard } from "../../components/cards/InfoCard.jsx";
import { StatusBadge } from "../../components/cards/StatusBadge.jsx";
import { DataTable } from "../../components/tables/DataTable.jsx";
import { TextField } from "../../components/forms/TextField.jsx";
import { SelectField } from "../../components/forms/SelectField.jsx";
import { displayValue, formatDateTime } from "../../utils/formatters.js";

export function AuditLogsPage() {
  const [logs, setLogs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");

  useEffect(() => {
    getAuditLogs().then((result) => {
      if (result?.error) {
        setLoadError("Cannot load data because backend is unavailable.");
        setLogs([]);
      } else {
        setLogs(Array.isArray(result) ? result : []);
      }
    }).finally(() => setLoading(false));
  }, []);

  return (
    <div className="grid gap-5">
      <header>
        <h1 className="page-title">Audit Logs</h1>
        <p className="page-note">Display high-level authentication, generation, validation, approval, deployment, and verification events returned by backend.</p>
      </header>
      <InfoCard title="Filters">
        <div className="grid gap-4 md:grid-cols-5">
          <TextField label="User" placeholder="Search user" />
          <TextField label="Router" placeholder="Router code" />
          <SelectField label="Event Type" value="" options={[{ value: "", label: "All Types" }]} />
          <SelectField label="Status" value="" options={[{ value: "", label: "All Statuses" }]} />
          <TextField label="Date Range" placeholder="Select range" />
        </div>
      </InfoCard>
      <InfoCard title="Audit Records">
        {loading && <div className="empty-state">Loading audit events...</div>}
        {!loading && loadError && <div className="empty-state">{loadError}</div>}
        {!loading && !loadError && (
          <DataTable
            rows={logs}
            emptyMessage="No audit events recorded yet."
            columns={[
              { header: "Time", render: (row) => formatDateTime(row.created_at || row.time) },
              { header: "User", render: (row) => displayValue(row.username || row.user_id) },
              { header: "Router", render: (row) => displayValue(row.router_code || row.router_id) },
              { header: "Event Type", render: (row) => displayValue(row.event_type) },
              { header: "Category", render: (row) => displayValue(row.event_category) },
              { header: "Status", render: (row) => <StatusBadge label={displayValue(row.event_status, "Unknown")} tone={row.event_status === "failed" ? "failed" : "neutral"} /> },
              { header: "Summary", render: (row) => displayValue(row.event_summary) },
              { header: "Details", render: (row) => <details><summary>Technical details</summary><pre className="mt-2 whitespace-pre-wrap text-xs">{JSON.stringify(row.event_details || {}, null, 2)}</pre></details> }
            ]}
          />
        )}
      </InfoCard>
    </div>
  );
}
