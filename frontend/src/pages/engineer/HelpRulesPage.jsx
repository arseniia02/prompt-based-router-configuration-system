import { InfoCard } from "../../components/cards/InfoCard.jsx";

export function HelpRulesPage() {
  return (
    <div className="grid max-w-4xl gap-5">
      <header>
        <h1 className="page-title">Help</h1>
        <p className="page-note">General guidance for requesting router configuration changes.</p>
      </header>
      <InfoCard title="Writing A Request">
        <ul className="list-disc space-y-2 pl-5 text-sm text-slate-700">
          <li>Choose the router and configuration domain before sending a request.</li>
          <li>Describe the required change with clear addresses, interfaces, VLAN IDs, or policy names.</li>
          <li>Review the generated commands and risk summary before approving deployment.</li>
        </ul>
      </InfoCard>
      <InfoCard title="Deployment">
        <ul className="list-disc space-y-2 pl-5 text-sm text-slate-700">
          <li>Configuration changes require approval before commands are sent.</li>
          <li>Use Refine Prompt when the generated configuration does not match your intent.</li>
          <li>Check the final deployment and verification result before leaving the workspace.</li>
        </ul>
      </InfoCard>
    </div>
  );
}
