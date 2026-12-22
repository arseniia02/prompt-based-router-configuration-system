import { useState } from "react";
import { InfoCard } from "../../components/cards/InfoCard.jsx";
import { TextField } from "../../components/forms/TextField.jsx";
import { changePassword, saveProfile } from "../../services/authApi.js";

const blankPasswords = {current: "", next: "", confirm: ""};
const levels = ["Low", "Medium", "High"];

export function AccountSettingsContent({ user, onUpdated }) {
  const [profile, setProfile] = useState({full_name: user.full_name || "", username: user.username, email: user.email});
  const [passwords, setPasswords] = useState(blankPasswords);
  const [profileStatus, setProfileStatus] = useState("");
  const [passwordStatus, setPasswordStatus] = useState("");
  const [profileBusy, setProfileBusy] = useState(false);
  const [passwordBusy, setPasswordBusy] = useState(false);
  const role = user.role_code || user.role;

  async function submitProfile(event) {
    event.preventDefault();
    setProfileBusy(true);
    const result = await saveProfile(profile);
    setProfileBusy(false);
    if (result?.error) setProfileStatus(result.message);
    else {
      setProfileStatus("Personal information saved.");
      onUpdated(result);
    }
  }

  async function submitPassword(event) {
    event.preventDefault();
    if (passwords.next !== passwords.confirm) {
      setPasswordStatus("New passwords do not match.");
      return;
    }
    setPasswordBusy(true);
    const result = await changePassword(passwords.current, passwords.next);
    setPasswordBusy(false);
    setPasswordStatus(result?.error ? result.message : "Password changed.");
    if (!result?.error) setPasswords(blankPasswords);
  }

  return <div className="mx-auto grid max-w-7xl gap-5">
    <header>
      <h1 className="page-title">Account Settings</h1>
      <p className="page-note">Manage your personal information and password.</p>
    </header>
    <div className="grid gap-5 xl:grid-cols-2">
      <InfoCard title="Personal Information">
        <form className="grid gap-4 sm:grid-cols-2" onSubmit={submitProfile}>
          <TextField label="Full Name" value={profile.full_name} onChange={(full_name) => setProfile({...profile, full_name})} />
          <TextField label="Username" value={profile.username} required onChange={(username) => setProfile({...profile, username})} />
          <TextField label="Email" type="email" value={profile.email} required onChange={(email) => setProfile({...profile, email})} />
          <div className="field text-sm"><span>Role</span><strong className="break-all">{role}</strong></div>
          <div className="field text-sm"><span>Account Status</span><strong>{user.account_status}</strong></div>
          {role === "NETWORK_ENGINEER" && <div className="field text-sm"><span>Configuration Privilege</span>
            <strong>Level {user.privilege_level} ({levels[user.privilege_level - 1]})</strong></div>}
          <div className="sm:col-span-2"><button className="btn btn-primary" disabled={profileBusy}>Save Personal Information</button></div>
          {profileStatus && <p className="text-sm sm:col-span-2" role="status">{profileStatus}</p>}
        </form>
      </InfoCard>
      <InfoCard title="Change Password">
        <form className="grid gap-4" onSubmit={submitPassword}>
          {[["current", "Current Password"], ["next", "New Password"], ["confirm", "Confirm New Password"]].map(([key, label]) =>
            <label className="field" key={key}><span>{label}</span>
              <input type="password" autoComplete={key === "current" ? "current-password" : "new-password"} required
                minLength={key === "current" ? undefined : 8} maxLength={1024} value={passwords[key]}
                onChange={(event) => setPasswords({...passwords, [key]: event.target.value})} />
            </label>)}
          <div><button className="btn btn-primary" disabled={passwordBusy}>Change Password</button></div>
          {passwordStatus && <p className="text-sm" role="status">{passwordStatus}</p>}
        </form>
      </InfoCard>
    </div>
  </div>;
}

export function EngineerAccountSettingsPage(props) {
  return <AccountSettingsContent {...props} />;
}
