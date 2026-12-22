import { useEffect, useState } from "react";
import { DataTable } from "../components/tables/DataTable.jsx";
import { InfoCard } from "../components/cards/InfoCard.jsx";
import { StatusBadge } from "../components/cards/StatusBadge.jsx";
import { getRequest, listAdministrators, listRequests, requestAction } from "../services/requestsApi.js";

const clock = new Intl.DateTimeFormat("en-US", {year: "numeric", month: "numeric", day: "numeric", hour: "numeric", minute: "2-digit"});
export const requestTime = (value) => value ? clock.format(new Date(value)) : "Not set";
export const statusLabel = (value) => value === "cancelled" ? "Canceled" :
  (value || "not_set").replaceAll("_", " ").replace(/^./, (letter) => letter.toUpperCase());
export const requestLabel = (value) => `REQ-${value.slice(0, 8).toUpperCase()}`;

export function RequestBadge({ value }) {
  const tone = ["approved", "successful", "passed", "success"].includes(value) ? "active"
    : ["rejected", "failed", "critical", "high"].includes(value) ? "failed"
      : ["pending", "warning", "unknown", "medium", "sending"].includes(value) ? "warning" : "neutral";
  return <StatusBadge label={statusLabel(value)} tone={tone} />;
}

export function RequestedChange({ row }) {
  return <dl className="grid gap-3 text-sm sm:grid-cols-2">
    <div className="sm:col-span-2"><dt className="font-semibold">Original request</dt><dd className="whitespace-pre-wrap break-words">{row.original_request}</dd></div>
    <div><dt className="font-semibold">Target router</dt><dd>{row.router_code}</dd></div>
    <div><dt className="font-semibold">Risk level</dt><dd><RequestBadge value={row.risk_level} /></dd></div>
    <div className="min-w-0 sm:col-span-2"><dt className="font-semibold">Generated commands</dt>
      <dd><pre className="mt-1 whitespace-pre-wrap break-words rounded bg-slate-100 p-3">{(row.generated_commands || []).join("\n") || "No configuration commands."}</pre></dd>
    </div>
    <div className="sm:col-span-2"><dt className="font-semibold">Explanation</dt><dd className="whitespace-pre-wrap break-words">{row.explanation}</dd></div>
  </dl>;
}

export function ApprovalRequestModal({ row, onClose, onSubmitted }) {
  const [admins, setAdmins] = useState([]);
  const [admin, setAdmin] = useState("");
  const [comment, setComment] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let active = true;
    listAdministrators().then((result) => {
      if (!active) return;
      if (result?.error) setError(result.message);
      else if (!result?.length) setError("No active administrator is available.");
      else setAdmins(result);
    });
    return () => { active = false; };
  }, []);

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    const result = await requestAction(row.request_id, "approval", {administrator_id: admin, comment});
    setBusy(false);
    if (result?.error) setError(result.message);
    else onSubmitted(result);
  }

  return <div className="workflow-overlay">
    <section className="workflow-dialog max-w-2xl" role="dialog" aria-modal="true" aria-labelledby="approval-title" onKeyDown={(e) => { if (e.key === "Escape" && !busy) onClose(); }}>
      <h2 className="mb-4 text-xl font-bold" id="approval-title">Request Administrator Approval</h2>
      <RequestedChange row={row} />
      <form className="mt-4 grid gap-3" onSubmit={submit}>
        <label className="field"><span>Select Administrator</span>
          <select value={admin} onChange={(e) => setAdmin(e.target.value)} required autoFocus>
            <option value="" disabled hidden>Choose a username</option>
            {admins.map((entry) => <option key={entry.user_id} value={entry.user_id}>{entry.username}</option>)}
          </select>
        </label>
        <label className="field"><span>Comment (optional)</span><textarea rows={3} maxLength={2000} value={comment} onChange={(e) => setComment(e.target.value)} /></label>
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        <div className="flex flex-wrap gap-2">
          <button className="btn btn-primary" disabled={!admin || busy}>Send for approval</button>
          <button className="btn" type="button" disabled={busy} onClick={onClose}>Cancel</button>
        </div>
      </form>
    </section>
  </div>;
}

export function RequestListPage({ admin = false, onProceedToDeployment }) {
  const [status, setStatus] = useState("pending");
  const [rows, setRows] = useState([]);
  const [selected, setSelected] = useState("");
  const [detail, setDetail] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [comment, setComment] = useState("");
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    let active = true;
    listRequests({status, offset}).then((result) => {
      if (!active) return;
      if (result?.error) setError(result.message);
      setRows(Array.isArray(result) ? result : []);
      setLoading(false);
    });
    return () => { active = false; };
  }, [status, offset, revision]);

  useEffect(() => {
    if (!selected) return;
    let active = true;
    getRequest(selected).then((result) => {
      if (!active) return;
      if (result?.error) setError(result.message);
      else setDetail(result);
    });
    return () => { active = false; };
  }, [selected]);

  async function action(kind, decision) {
    setBusy(true);
    setError("");
    const result = await requestAction(detail.request_id, kind, {decision, comment});
    setBusy(false);
    if (result?.error) setError(result.message);
    else {
      setDetail(await getRequest(detail.request_id));
      setRevision((value) => value + 1);
    }
  }

  function changeList(nextStatus, nextOffset) {
    setSelected("");
    setDetail(null);
    setComment("");
    setError("");
    setLoading(true);
    setStatus(nextStatus);
    setOffset(nextOffset);
  }

  return <div className="grid gap-5">
    {admin && <header><h1 className="page-title">Approval Requests</h1><p className="page-note">Administrator review and decision history</p></header>}
    <InfoCard>
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <h1 className="text-lg font-semibold">{admin ? "Administrator Review Queue" : "My Requests"}</h1>
        <label className="field"><span>Approval status</span><select value={status} onChange={(e) => changeList(e.target.value, 0)}>
          {["pending", "approved", "rejected", "cancelled"].map((item) => <option value={item} key={item}>{statusLabel(item)}</option>)}
        </select></label>
      </div>
      {error && <p role="alert" className="mb-3 text-sm text-red-700">{error}</p>}
      <div className="request-table"><DataTable rows={rows} renderDetails={renderDetails} emptyMessage={loading ? "Loading requests..." : "No requests match this status."} columns={[
        {header: "Request", render: (row) => <button type="button" className="text-primary underline" aria-expanded={selected === row.request_id} onClick={() => {
          setDetail(null); setComment(""); setError(""); setSelected(selected === row.request_id ? "" : row.request_id);
        }}>{requestLabel(row.request_id)}</button>},
        {header: "Router", render: (row) => row.router_code},
        {header: "Risk", render: (row) => statusLabel(row.risk_level)},
        {header: "Approval", render: (row) => <RequestBadge value={row.approval_status} />},
        {header: "Sending", render: (row) => <RequestBadge value={row.sending_status} />},
        {header: "Verification", render: (row) => <RequestBadge value={row.verification_status} />},
        {header: "Decision time", render: (row) => requestTime(row.decided_at)},
        {header: "Request sent time", render: (row) => requestTime(row.submitted_at)}
      ]} /></div>
      {(offset > 0 || rows.length === 100) && <div className="mt-3 flex gap-2">
        <button className="btn" disabled={!offset || loading} onClick={() => changeList(status, offset - 100)}>Previous</button>
        <button className="btn" disabled={rows.length < 100 || loading} onClick={() => changeList(status, offset + 100)}>Next</button>
      </div>}
    </InfoCard>
  </div>;

  function renderDetails(row) {
    if (selected !== row.request_id) return null;
    if (!detail) return error ? null : <p role="status">Loading request details…</p>;
    if (detail.error || detail.request_id !== selected) return null;
    return <InfoCard title={`${requestLabel(detail.request_id)} · Request Details`}>
      <dl className="mb-4 grid gap-3 text-sm sm:grid-cols-3">
        <div><dt className="font-semibold">Requester</dt><dd>{detail.requester}</dd></div>
        <div><dt className="font-semibold">Privilege at submission</dt><dd>Level {detail.privilege_at_submission}</dd></div>
        <div><dt className="font-semibold">Submitted</dt><dd>{requestTime(detail.submitted_at)}</dd></div>
        <div><dt className="font-semibold">Reviewed by</dt><dd>{detail.reviewed_by}</dd></div>
      </dl>
      <details className="mb-4 rounded border border-slate-200 p-3">
        <summary className="cursor-pointer font-semibold text-primary">Requested change</summary>
        <div className="mt-3"><RequestedChange row={detail} /></div>
      </details>
      {detail.comment && <p className="mb-3 break-words text-sm"><strong>Engineer comment:</strong> {detail.comment}</p>}
      {detail.decision_comment && <p className="mb-3 break-words text-sm"><strong>Decision comment:</strong> {detail.decision_comment}</p>}
      {detail.events?.length > 0 && <details className="mb-4 text-sm">
        <summary className="cursor-pointer font-semibold text-primary">Activity history</summary>
        <ul className="mt-2 grid gap-2">{detail.events.map((event, index) => <li key={index}>{requestTime(event.created_at)} · {event.summary} <RequestBadge value={event.status} /></li>)}</ul>
      </details>}
      {admin && detail.approval_status === "pending" && <div className="grid gap-3">
        <label className="field"><span>Decision comment</span><textarea rows={2} maxLength={2000} value={comment} onChange={(e) => setComment(e.target.value)} /></label>
        <div className="flex gap-2"><button className="btn btn-primary" disabled={busy} onClick={() => action("decision", "approved")}>Approve</button>
          <button className="btn btn-danger" disabled={busy} onClick={() => action("decision", "rejected")}>Reject</button></div>
      </div>}
      {!admin && detail.approval_status === "approved" && detail.sending_status === "not_sent" &&
        <button className="btn btn-primary" type="button" disabled={busy}
          onClick={() => onProceedToDeployment?.(detail.request_id)}>Proceed to Deployment</button>}
      {!admin && ["pending", "approved"].includes(detail.approval_status) && detail.sending_status === "not_sent" &&
        <button className="btn btn-danger" disabled={busy} onClick={() => action("cancel")}>Cancel request</button>}
    </InfoCard>;
  }
}
