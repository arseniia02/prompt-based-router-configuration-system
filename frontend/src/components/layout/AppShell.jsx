const adminNav = [
  ["dashboard", "Dashboard"],
  ["users", "User Management"],
  ["routers", "Router Connections"],
  ["audit", "Audit Logs"],
  ["account", "Account Settings"]
];

const engineerNav = [
  ["chat", "Chat Workspace"]
];

const engineerUtilityNav = [
  ["account", "Account"],
  ["help", "Help"]
];

export function AppShell({ role, user, currentPage, onNavigate, onLogout, children }) {
  const navItems = role === "ADMIN" ? adminNav : engineerNav;
  const displayName = user?.username || user?.email || "Authorized User";
  const utilityItems = role === "ADMIN" ? [] : engineerUtilityNav;

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="flex h-14 items-center gap-3 border-b border-slate-200 bg-white px-6">
        <div className="grid h-7 w-7 place-items-center rounded border border-blue-200 bg-blue-50 text-sm font-bold text-primary">N</div>
        <strong className="text-sm text-slate-950">Prompt-Based Network Intelligence Application for Automation of Network Router Configuration</strong>
        <span className="ml-auto text-sm text-slate-600">{displayName}</span>
      </header>
      <div className="grid min-h-[calc(100vh-3.5rem)] grid-cols-[220px_1fr]">
        <aside className="flex flex-col justify-between border-r border-slate-200 bg-white p-4">
          <nav className="grid gap-1">
            {navItems.map(([key, label]) => (
              <button
                key={key}
                className={`rounded px-3 py-2 text-left text-sm font-medium ${currentPage === key ? "bg-blue-50 text-blue-700" : "text-slate-700 hover:bg-slate-50"}`}
                onClick={() => onNavigate(key)}
              >
                {label}
              </button>
            ))}
          </nav>
          <div className="border-t border-slate-200 pt-4">
            <nav className="grid gap-1">
              {utilityItems.map(([key, label]) => (
                <button
                  key={key}
                  className={`rounded px-3 py-2 text-left text-sm font-medium ${currentPage === key ? "bg-blue-50 text-blue-700" : "text-slate-700 hover:bg-slate-50"}`}
                  onClick={() => onNavigate(key)}
                >
                  {label}
                </button>
              ))}
            </nav>
            <button className="mt-2 rounded px-3 py-2 text-left text-sm font-medium text-red-600 hover:bg-red-50" onClick={onLogout}>
              Logout
            </button>
          </div>
        </aside>
        <main className="p-7">{children}</main>
      </div>
    </div>
  );
}
