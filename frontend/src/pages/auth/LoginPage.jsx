import { useState } from "react";
import { login } from "../../services/authApi.js";
import { TextField } from "../../components/forms/TextField.jsx";

export function LoginPage({ onLogin, onBackToLanding, accessError }) {
  const [form, setForm] = useState({ usernameOrEmail: "", password: "" });
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    setError("");
    const session = await login(form);
    if (session?.error) {
      setError(session.message || "Cannot connect to backend. Please start the backend server and try again.");
      return;
    }
    if (!session?.user) {
      setError("Login is unavailable until the backend authentication endpoint is connected.");
      return;
    }
    onLogin(session.user);
  }

  return (
    <div className="grid min-h-screen place-items-center bg-white px-6">
      <form className="w-full max-w-md rounded-md border border-slate-200 bg-white p-7 shadow-sm" onSubmit={submit}>
        <h1 className="text-center text-2xl font-bold text-slate-950">Secure Workspace Login</h1>
        <p className="mt-2 text-center text-sm text-slate-600">Access is limited to authorized users.</p>
        <div className="mt-6 grid gap-4">
          <TextField label="Username or Email" value={form.usernameOrEmail} onChange={(value) => setForm({ ...form, usernameOrEmail: value })} required />
          <TextField label="Password" type="password" value={form.password} onChange={(value) => setForm({ ...form, password: value })} required />
        </div>
        {(error || accessError) && <p className="mt-4 rounded bg-red-50 p-3 text-sm text-red-700">{error || accessError}</p>}
        <button className="btn btn-primary mt-5 w-full" type="submit">Login</button>
        <button className="btn mt-3 w-full" type="button" onClick={onBackToLanding}>Back to Entry Page</button>
      </form>
    </div>
  );
}
