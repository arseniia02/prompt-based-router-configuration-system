import { useState } from "react";
import { StatusBadge } from "../cards/StatusBadge.jsx";

export function DeploymentAuthorizationModal({ riskLevel, authorizationType = "deployment", onCancel, onAuthorize }) {
  const [password, setPassword] = useState("");

  function submit(event) {
    event.preventDefault();
    onAuthorize({ password });
  }

  const isStateAuthorization = authorizationType === "state";

  return (
    <div className="workflow-overlay">
      <form className="workflow-dialog max-w-md text-center" role="dialog" aria-modal="true" aria-labelledby="authorization-title" onSubmit={submit}
        onKeyDown={(e) => { if (e.key === "Escape") onCancel(); }}>
        <h2 className="text-xl font-bold text-slate-950" id="authorization-title">{isStateAuthorization ? "Router State Authorization Required" : "Deployment Authorization Required"}</h2>
        <p className="mt-2 text-sm text-slate-600">
          {isStateAuthorization
            ? "Authorization is required before current router state details are collected and displayed."
            : "Deployment authorization is required before commands are sent to the router."}
        </p>
        {!isStateAuthorization && riskLevel && (
          <div className="mt-4">
            <StatusBadge label={`Risk Level: ${riskLevel}`} tone={riskLevel} />
          </div>
        )}
        <div className="mt-5 grid gap-4 text-left">
          <label className="field"><span>Confirm Password</span><input type="password" placeholder="Enter password" autoFocus autoComplete="current-password"
            value={password} onChange={(event) => setPassword(event.target.value)} required /></label>
        </div>
        <div className="mt-6 flex justify-center gap-3">
          <button className="btn btn-primary" disabled={!password}>{isStateAuthorization ? "Authorize" : "Authorize Deployment"}</button>
          <button className="btn" type="button" onClick={onCancel}>{isStateAuthorization ? "Cancel" : "Cancel and Review"}</button>
        </div>
      </form>
    </div>
  );
}
