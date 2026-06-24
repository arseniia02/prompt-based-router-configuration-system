export function LandingPage({ adminExists, backendMessage, onLogin, onInitialAdminRegistration }) {
  const setupStatus = adminExists === null
    ? "Administrator setup status is not available until the backend and database respond."
    : "Normal users cannot self-register. Additional users are created by an Administrator.";

  return (
    <div className="grid min-h-screen place-items-center bg-white px-6">
      <section className="w-full max-w-2xl rounded-md border border-slate-200 bg-white p-8 text-center shadow-sm">
        <div className="mx-auto mb-5 grid h-10 w-10 place-items-center rounded border border-blue-200 bg-blue-50 text-sm font-bold text-primary">N</div>
        <h1 className="text-3xl font-bold leading-tight text-slate-950">
          Network Intelligence Workspace
        </h1>
        <p className="mx-auto mt-4 max-w-xl text-sm leading-6 text-slate-600">
          Controlled router configuration through natural language requests, validation, approval, and verification.
        </p>
        <div className="mt-7 flex flex-col justify-center gap-3 sm:flex-row">
          <button className="btn btn-primary" onClick={onLogin}>Login</button>
          <button className="btn" onClick={onInitialAdminRegistration}>Registration</button>
        </div>
        <p className="mt-5 text-sm text-slate-500">{setupStatus}</p>
        {backendMessage && <p className="mt-3 rounded bg-amber-50 p-3 text-sm text-amber-700">{backendMessage}</p>}
      </section>
    </div>
  );
}
