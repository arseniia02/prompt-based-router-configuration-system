import { useState } from "react";

const adminNav = [
  ["dashboard", "Dashboard"], ["users", "User Management"], ["routers", "Router Connections"],
  ["approvals", "Approval Requests"], ["audit", "Audit Logs"]
];
const engineerNav = [["chat", "Chat Workspace"], ["requests", "My Requests"]];

export function AppShell({ role, user, currentPage, onNavigate, onLogout, children }) {
  const [sidebarOpen, setSidebarOpen] = useState(() => window.innerWidth >= 768);
  const isAdmin = role === "ADMIN";
  const navigation = (items) => items.map(([key, label]) => (
    <button key={key} aria-current={currentPage === key ? "page" : undefined} onClick={() => {
      onNavigate(key);
      if (window.innerWidth < 768) setSidebarOpen(false);
    }}>{label}</button>
  ));

  return (
    <div className="app-shell">
      <header className="app-header">
        <button type="button" className="btn sidebar-toggle" aria-label={sidebarOpen ? "Close sidebar" : "Open sidebar"}
          aria-expanded={sidebarOpen} aria-controls="app-navigation" title={sidebarOpen ? "Close sidebar" : "Open sidebar"}
          onClick={() => setSidebarOpen(!sidebarOpen)}>
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
            <rect x="3" y="4" width="18" height="16" rx="2" /><path d="M9 4v16" />
          </svg>
        </button>
        <span className="app-mark" aria-hidden="true">N</span>
        <strong className="text-sm">Prompt-Based Network Intelligence Application</strong>
        <span className="app-username">{user.username}</span>
      </header>
      <div className={`app-body${sidebarOpen ? " sidebar-open" : ""}`}>
        {sidebarOpen && <aside className="app-sidebar" id="app-navigation">
          <nav aria-label="Workspace">{navigation(isAdmin ? adminNav : engineerNav)}</nav>
          <nav aria-label="Account" className="app-sidebar-bottom">
            {navigation(isAdmin ? [["account", "Account Settings"]] : [["account", "Account Settings"], ["help", "Help"]])}
            <button onClick={onLogout}>Logout</button>
          </nav>
        </aside>}
        <main className="app-content" key={currentPage}>{children}</main>
      </div>
    </div>
  );
}
