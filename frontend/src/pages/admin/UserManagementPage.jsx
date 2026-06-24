import { useEffect, useState } from "react";
import { getUsers, createUser, resetUserPassword } from "../../services/usersApi.js";
import { InfoCard } from "../../components/cards/InfoCard.jsx";
import { StatusBadge } from "../../components/cards/StatusBadge.jsx";
import { DataTable } from "../../components/tables/DataTable.jsx";
import { TextField } from "../../components/forms/TextField.jsx";
import { SelectField } from "../../components/forms/SelectField.jsx";

export function UserManagementPage() {
  const [users, setUsers] = useState([]);
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [form, setForm] = useState({ fullName: "", username: "", email: "", role: "NETWORK_ENGINEER", accountStatus: "active", temporaryPassword: "" });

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
    const result = await createUser(form);
    setNotice(result?.error || !result ? "Cannot create user because backend is unavailable." : "Credentials created. Share them securely with the user.");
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
              { header: "Status", render: (row) => <StatusBadge label={row.account_status || "Unknown"} tone={row.account_status === "active" ? "active" : "neutral"} /> },
              { header: "Actions", render: (row) => <button className="btn" onClick={() => resetUserPassword(row.user_id)}>Reset Password</button> }
            ]}
          />
        )}
      </InfoCard>
    </div>
  );
}
