import { InfoCard } from "../../components/cards/InfoCard.jsx";
import { StatusBadge } from "../../components/cards/StatusBadge.jsx";
import { TextField } from "../../components/forms/TextField.jsx";
import { displayValue } from "../../utils/formatters.js";

export function AccountSettingsContent({ user }) {
  return (
    <div className="grid max-w-4xl gap-5">
      <header>
        <h1 className="page-title">Account Settings</h1>
        <p className="page-note">Account data is loaded from the authenticated backend session.</p>
      </header>
      <InfoCard title="Personal Information">
        <div className="grid gap-4 md:grid-cols-2">
          <TextField label="Full Name" value={displayValue(user?.full_name, "")} disabled />
          <TextField label="Username" value={displayValue(user?.username, "")} disabled />
          <TextField label="Email" value={displayValue(user?.email, "")} disabled />
          <TextField label="Role" value={displayValue(user?.role_code || user?.role, "")} disabled />
          <TextField label="Account Status" value={displayValue(user?.account_status, "")} disabled />
        </div>
      </InfoCard>
      <InfoCard title="Security & Authentication">
        <div className="flex items-center justify-between border-b border-slate-100 py-3">
          <div>
            <strong>Password Management</strong>
            <p className="text-sm text-slate-600">Passwords are never shown after creation.</p>
          </div>
          <button className="btn">Change Password</button>
        </div>
        <div className="flex items-center justify-between py-3">
          <div>
            <strong>Multi-Factor Authentication</strong>
            <p className="text-sm text-slate-600">Used for deployment authorization when enabled by backend.</p>
          </div>
          <StatusBadge label={user?.mfa_enabled ? "Enabled" : "Not enabled"} tone={user?.mfa_enabled ? "active" : "neutral"} />
        </div>
      </InfoCard>
    </div>
  );
}

export function EngineerAccountSettingsPage({ user }) {
  return <AccountSettingsContent user={user} />;
}
