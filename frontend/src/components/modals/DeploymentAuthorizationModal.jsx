import { useState } from "react";
import { TextField } from "../forms/TextField.jsx";
import { StatusBadge } from "../cards/StatusBadge.jsx";

export function DeploymentAuthorizationModal({ riskLevel, authorizationType = "deployment", mfaEnabled, onCancel, onAuthorize }) {
  const [password, setPassword] = useState("");
  const [oneTimeCode, setOneTimeCode] = useState("");

  function submit() {
    onAuthorize({ password, oneTimeCode: mfaEnabled ? oneTimeCode : undefined });
  }

  const isStateAuthorization = authorizationType === "state";

  return (
    <div className="fixed inset-0 grid place-items-center bg-slate-100/80 px-6 backdrop-blur-sm">
      <section className="w-full max-w-md rounded-md border border-slate-200 bg-white p-7 text-center shadow-xl">
        <h2 className="text-xl font-bold text-slate-950">{isStateAuthorization ? "Router State Authorization Required" : "Deployment Authorization Required"}</h2>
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
          <TextField label="Confirm Password" type="password" value={password} onChange={setPassword} required />
          {mfaEnabled && <TextField label="One-Time Code" value={oneTimeCode} onChange={setOneTimeCode} placeholder="Enter code" />}
        </div>
        <div className="mt-6 flex justify-center gap-3">
          <button className="btn btn-primary" disabled={!password} onClick={submit}>{isStateAuthorization ? "Authorize and Show State" : "Authorize Deployment"}</button>
          <button className="btn" onClick={onCancel}>{isStateAuthorization ? "Cancel" : "Cancel and Review"}</button>
        </div>
      </section>
    </div>
  );
}
