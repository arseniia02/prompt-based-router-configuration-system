import { useEffect, useState } from "react";
import { getUsers, createUser, resetUserPassword, updatePrivilege } from "../../services/usersApi.js";
import { InfoCard } from "../../components/cards/InfoCard.jsx";
import { StatusBadge } from "../../components/cards/StatusBadge.jsx";
import { DataTable } from "../../components/tables/DataTable.jsx";
import { TextField } from "../../components/forms/TextField.jsx";
import { SelectField } from "../../components/forms/SelectField.jsx";

const levels = ["Low", "Medium", "High"].map((risk, i) => ({value: String(i + 1), label: `Level ${i + 1} (${risk})`}));
const isEngineer = (row) => (row.role_code || row.role) === "NETWORK_ENGINEER";

export function UserManagementPage() {
  const [users, setUsers] = useState([]);
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [form, setForm] = useState({ fullName: "", username: "", email: "", role: "NETWORK_ENGINEER", accountStatus: "active", temporaryPassword: "", privilege_level: 1 });
  const [privilege, setPrivilege] = useState({user: "", level: "1"});
  const [privilegeNotice, setPrivilegeNotice] = useState("");
  const [reset, setReset] = useState(null);
  const engineers = users.filter(isEngineer);
  const selectedEngineer = engineers.find((row) => row.user_id === privilege.user) ?? engineers[0];
  const privilegeLevel = selectedEngineer && selectedEngineer.user_id === privilege.user
    ? privilege.level
    : String(selectedEngineer?.privilege_level ?? 1);

  useEffect(() => {
    getUsers().then((result) => {
      if (result?.error) {
        setLoadError("Cannot load data because backend is unavailable.");
        setUsers([]);
      } else {
        setUsers(Array.isArray(result) ? result : []);
      }
    }).finally(() => setLoading(false));
  }, []);

  function update(field, value) {
    setForm({ ...form, [field]: value });
  }

  async function submit(event) {
    event.preventDefault();
    const result = await createUser({...form, privilege_level: Number(form.privilege_level)});
    setNotice(result?.error || "User created.");
    if (!result?.error) {
      setUsers((previous) => [...previous, result].sort((a, b) => a.username.localeCompare(b.username)));
      setForm((previous) => ({...previous, fullName: "", username: "", email: "", temporaryPassword: ""}));
    }
  }

  async function savePrivilege(event) {
    event.preventDefault();
    if (!selectedEngineer) return;
    const result = await updatePrivilege(selectedEngineer.user_id, privilegeLevel);
    setPrivilegeNotice(result?.error ? result.message : "Privilege updated.");
    if (!result?.error) setUsers((previous) => previous.map((row) => row.user_id === result.user_id ? result : row));
  }

  return (
    <div className="grid gap-5">
      <header>
        <h1 className="page-title">User Management</h1>
        <p className="page-note">Create users, assign roles, activate or disable accounts, and reset passwords.</p>
      </header>
      <InfoCard title="Create User">
        <form className="grid gap-4 md:grid-cols-2" onSubmit={submit}>
          <TextField label="Full Name" value={form.fullName} onChange={(value) => update("fullName", value)} />
          <TextField label="Username" value={form.username} onChange={(value) => update("username", value)} />
          <TextField label="Email" value={form.email} onChange={(value) => update("email", value)} />
          <SelectField label="Role" value={form.role} onChange={(value) => update("role", value)} options={[{ value: "ADMIN", label: "Administrator" }, { value: "NETWORK_ENGINEER", label: "Network Engineer" }]} />
          <SelectField label="Account Status" value={form.accountStatus} onChange={(value) => update("accountStatus", value)} options={[{ value: "active", label: "Active" }, { value: "disabled", label: "Disabled" }]} />
          <TextField label="Temporary Password" type="password" value={form.temporaryPassword} onChange={(value) => update("temporaryPassword", value)} />
          {form.role === "NETWORK_ENGINEER" && <SelectField label="Configuration Privilege" value={String(form.privilege_level)} options={levels} onChange={(value) => update("privilege_level", value)} />}
          <div className="md:col-span-2">
            <button className="btn btn-primary" type="submit">Create User</button>
          </div>
        </form>
        {notice && <p className="mt-4 text-sm text-slate-600">{notice}</p>}
      </InfoCard>
      <InfoCard title="Authorized Users">
        {loading && <div className="empty-state">Loading users...</div>}
        {!loading && loadError && <div className="empty-state">{loadError}</div>}
        {!loading && !loadError && (
          <DataTable
            rows={users}
            emptyMessage="No users found. Create a user to begin."
            columns={[
              { header: "Full Name", render: (row) => row.full_name },
              { header: "Username", render: (row) => row.username },
              { header: "Email", render: (row) => row.email },
              { header: "Role", render: (row) => row.role_code || row.role },
              { header: "Configuration Privilege", render: (row) => isEngineer(row) ? levels[Number(row.privilege_level) - 1]?.label : "-" },
              { header: "Status", render: (row) => <StatusBadge label={row.account_status || "Unknown"} tone={row.account_status === "active" ? "active" : "neutral"} /> },
              { header: "Actions", render: (row) => <button className="btn" onClick={() => setReset({ user: row, password: "", error: "" })}>Reset Password</button> }
            ]}
          />
        )}
      </InfoCard>
      <InfoCard title="Configuration Privilege">
        {selectedEngineer ? <form className="grid items-end gap-3 md:grid-cols-[1fr_1fr_auto]" onSubmit={savePrivilege}>
          <SelectField label="Network Engineer" value={selectedEngineer.user_id} options={engineers.map((row) => ({value: row.user_id, label: row.username}))} onChange={(id) => {
            setPrivilegeNotice("");
            setPrivilege({user: id, level: String(engineers.find((row) => row.user_id === id)?.privilege_level ?? 1)});
          }} />
          <SelectField label="Privilege level" value={privilegeLevel} options={levels} onChange={(level) => setPrivilege({user: selectedEngineer.user_id, level})} />
          <button className="btn btn-primary">Save Privilege</button>
        </form> : <div className="empty-state">{loading ? "Loading engineers…" : loadError || "No network engineers available."}</div>}
        {privilegeNotice && <p className="mt-3 text-sm" role="status">{privilegeNotice}</p>}
      </InfoCard>
      {reset && <div className="workflow-overlay"><form className="workflow-dialog max-w-md grid gap-3" role="dialog" aria-modal="true" aria-labelledby="reset-title" onSubmit={async (event) => {
        event.preventDefault();
        const result = await resetUserPassword(reset.user.user_id, reset.password);
        if (result?.error) setReset({...reset, error: result.error});
        else { setReset(null); setNotice("Password reset."); }
      }}>
        <h2 className="font-bold" id="reset-title">Reset password for {reset.user.username}</h2>
        <label className="field"><span>Temporary Password</span><input type="password" autoComplete="new-password" value={reset.password} required minLength={8}
          onChange={(event) => setReset({...reset, password: event.target.value})} /></label>
        {reset.error && <p role="alert">{reset.error}</p>}
        <div className="flex gap-2"><button className="btn btn-primary">Reset Password</button><button type="button" className="btn" onClick={() => setReset(null)}>Cancel</button></div>
      </form></div>}
    </div>
  );
}
