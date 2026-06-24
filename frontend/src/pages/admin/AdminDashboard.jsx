import { useEffect, useState } from "react";
import { InfoCard } from "../../components/cards/InfoCard.jsx";
import { StatusBadge } from "../../components/cards/StatusBadge.jsx";
import { getDashboardSummary } from "../../services/dashboardApi.js";
import { displayValue, formatDateTime } from "../../utils/formatters.js";

export function AdminDashboard() {
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");

  useEffect(() => {
    getDashboardSummary()
      .then((result) => {
        if (result?.error) {
          setLoadError("Cannot load dashboard because backend is unavailable.");
          setSummary(null);
        } else {
          setLoadError("");
          setSummary(result);
        }
      })
      .finally(() => setLoading(false));
  }, []);

  const users = summary?.users || {};
  const routers = summary?.routers || {};
  const connection = summary?.connection_health || {};
  const audit = summary?.audit || {};

  return (
    <div className="grid gap-5">
      <header>
        <h1 className="page-title">Dashboard</h1>
        <p className="page-note">System overview from backend users, router connections, connection tests, and audit events.</p>
      </header>
      {loading && <div className="empty-state">Loading dashboard summary...</div>}
      {!loading && loadError && <div className="empty-state">{loadError}</div>}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <InfoCard title="Users">
          <Metric value={users.total} label={`${displayValue(users.active, 0)} active, ${displayValue(users.disabled, 0)} disabled`} />
        </InfoCard>
        <InfoCard title="Routers">
          <Metric value={routers.total} label={`${displayValue(routers.active, 0)} active, ${displayValue(routers.reachable, 0)} reachable`} />
        </InfoCard>
        <InfoCard title="Connection Health">
          {connection.last_status ? (
            <div className="grid gap-2">
              <StatusBadge label={connection.last_status} tone={connection.last_status === "reachable" ? "reachable" : "failed"} />
              <p className="text-sm text-slate-600">{displayValue(connection.last_router_code)} tested {formatDateTime(connection.last_connection_test)}</p>
            </div>
          ) : (
            <p className="text-sm text-slate-600">No connection tests recorded yet.</p>
          )}
        </InfoCard>
        <InfoCard title="Audit Events">
          <Metric value={audit.total} label={`${displayValue(audit.failed, 0)} failed events`} />
          {audit.latest_event_type && <p className="mt-2 text-xs text-slate-500">Latest: {audit.latest_event_type} at {formatDateTime(audit.latest_event_time)}</p>}
        </InfoCard>
      </div>
    </div>
  );
}

function Metric({ value, label }) {
  return (
    <div className="grid gap-2">
      <p className="text-2xl font-bold text-slate-950">{displayValue(value, 0)}</p>
      <p className="text-sm text-slate-600">{label}</p>
    </div>
  );
}
