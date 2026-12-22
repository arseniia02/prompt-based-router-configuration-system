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
          <li>Confirm your password before sending a configuration. Changes above your privilege also require administrator approval.</li>
          <li>Use Refine Prompt when the generated configuration does not match your intent.</li>
          <li>Check the final deployment and verification result before leaving the workspace.</li>
        </ul>
      </InfoCard>
      <InfoCard title="Privilege Levels">
        <ul className="list-disc space-y-2 pl-5 text-sm text-slate-700">
          <li><strong>Level 1 (Low):</strong> Up to Low risk without administrator approval.</li>
          <li><strong>Level 2 (Medium):</strong> Up to Medium risk without administrator approval.</li>
          <li><strong>Level 3 (High):</strong> Up to High risk without administrator approval.</li>
          <li>Requests above your level require administrator approval. Critical-risk changes cannot be applied.</li>
        </ul>
      </InfoCard>
      <InfoCard title="Requesting a Rule Change">
        <ul className="list-disc space-y-2 pl-5 text-sm text-slate-700">
          <li>In Chat Workspace, choose a router and configuration domain. Describe the rule to add, change, or remove and where it should apply.</li>
          <li>Check the generated commands, validation result, and risk level. Select Authorize and confirm your password. If approval is required, choose an administrator by username and submit the request, or cancel.</li>
          <li>Check the decision in My Requests. After approval, open the request in Chat Workspace, confirm your password again, and select Send Configuration.</li>
        </ul>
      </InfoCard>
    </div>
  );
}
