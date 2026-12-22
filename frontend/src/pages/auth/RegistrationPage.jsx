import { useState } from "react";
import { createInitialAdmin } from "../../services/authApi.js";
import { TextField } from "../../components/forms/TextField.jsx";

export function RegistrationPage({ adminExists, onCreated, onBackToLanding, onLogin }) {
  const [form, setForm] = useState({ fullName: "", username: "", email: "", password: "", confirmPassword: "" });
  const [error, setError] = useState("");

  function update(field, value) {
    setForm({ ...form, [field]: value });
  }

  async function submit(event) {
    event.preventDefault();
    setError("");
    if (form.password !== form.confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    if (adminExists === true) {
      setError("Administrator already exists. Please log in.");
      return;
    }
    const result = await createInitialAdmin(form);
    if (result?.error) {
      setError(result.message || "Cannot verify administrator setup status. Please start the backend server first.");
      return;
    }
    if (!result?.user) {
      setError("Cannot verify administrator setup status. Please start the backend server first.");
      return;
    }
    onCreated();
  }

  return (
    <div className="grid min-h-screen place-items-center bg-white px-6">
      <form className="w-full max-w-xl rounded-md border border-slate-200 bg-white p-7 shadow-sm" onSubmit={submit}>
        <div className="mx-auto mb-4 grid h-10 w-10 place-items-center rounded border border-blue-200 bg-blue-50 text-sm font-bold text-primary">N</div>
        <h1 className="text-center text-2xl font-bold text-slate-950">Create Account</h1>
        <p className="mt-2 text-center text-sm text-slate-600">Create the administrator account before using the system.</p>
        <div className="mt-6 grid gap-4 md:grid-cols-2">
          <TextField label="Full Name" value={form.fullName} onChange={(value) => update("fullName", value)} required />
          <TextField label="Username" value={form.username} onChange={(value) => update("username", value)} required />
          <TextField label="Email" value={form.email} onChange={(value) => update("email", value)} required />
          <TextField label="Password" type="password" value={form.password} onChange={(value) => update("password", value)} required />
          <TextField label="Confirm Password" type="password" value={form.confirmPassword} onChange={(value) => update("confirmPassword", value)} required />
        </div>
        {adminExists === true && <p className="mt-4 rounded bg-amber-50 p-3 text-sm text-amber-700">Administrator already exists. <button className="font-semibold text-primary underline" type="button" onClick={onLogin}>Please log in.</button></p>}
        {adminExists === null && <p className="mt-4 rounded bg-amber-50 p-3 text-sm text-amber-700">Administrator setup status cannot be verified. Start the backend and PostgreSQL, then try again.</p>}
        {error && <p className="mt-4 rounded bg-red-50 p-3 text-sm text-red-700">{error}</p>}
        <button className="btn btn-primary mt-5 w-full" type="submit" disabled={adminExists === true}>Create Account</button>
        <button className="btn mt-3 w-full" type="button" onClick={onBackToLanding}>Back to Entry Page</button>
      </form>
    </div>
  );
}
