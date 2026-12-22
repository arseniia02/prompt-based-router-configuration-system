import { useEffect, useState } from "react";
import { AppShell } from "./components/layout/AppShell.jsx";
import { checkInitialAdminExists, getCurrentUser, logout } from "./services/authApi.js";
import { LandingPage } from "./pages/auth/LandingPage.jsx";
import { LoginPage } from "./pages/auth/LoginPage.jsx";
import { RegistrationPage } from "./pages/auth/RegistrationPage.jsx";
import { AdminDashboard } from "./pages/admin/AdminDashboard.jsx";
import { UserManagementPage } from "./pages/admin/UserManagementPage.jsx";
import { RouterConnectionsPage } from "./pages/admin/RouterConnectionsPage.jsx";
import { AuditLogsPage } from "./pages/admin/AuditLogsPage.jsx";
import { AdminAccountSettingsPage } from "./pages/admin/AdminAccountSettingsPage.jsx";
import { ChatWorkspacePage } from "./pages/engineer/ChatWorkspacePage.jsx";
import { EngineerAccountSettingsPage } from "./pages/engineer/EngineerAccountSettingsPage.jsx";
import { HelpRulesPage } from "./pages/engineer/HelpRulesPage.jsx";
import { RequestListPage } from "./pages/RequestViews.jsx";

export function App() {
  const [adminExists, setAdminExists] = useState(null);
  const [currentUser, setCurrentUser] = useState(null);
  const [publicPage, setPublicPage] = useState("landing");
  const [page, setPage] = useState("dashboard");
  const [deploymentRequestId, setDeploymentRequestId] = useState("");
  const [accessError, setAccessError] = useState("");

  useEffect(() => {
    checkInitialAdminExists().then(setAdminExists);
    if (sessionStorage.getItem("access_token")) {
      getCurrentUser().then((user) => {
        if (user && sessionStorage.getItem("access_token")) {
          setCurrentUser(user);
          setPage(getDefaultPage(user));
        }
      });
    }
    const expire = () => {
      setCurrentUser(null);
      setPublicPage("login");
      setAccessError("Your session expired. Please log in again.");
    };
    window.addEventListener("session-expired", expire);
    return () => window.removeEventListener("session-expired", expire);
  }, []);

  if (!currentUser) {
    if (publicPage === "login") {
      return (
        <LoginPage
          accessError={accessError}
          onBackToLanding={() => {
            setAccessError("");
            setPublicPage("landing");
          }}
          onLogin={(user) => {
            const role = getRole(user);

            if (!isActiveUser(user) || !["ADMIN", "NETWORK_ENGINEER"].includes(role)) {
              setAccessError("Access denied. Account is disabled or role is not authorized.");
              return;
            }

            setCurrentUser(user);
            setPage(getDefaultPage(user));
          }}
        />
      );
    }

    if (publicPage === "registration") {
      return (
        <RegistrationPage
          adminExists={adminExists}
          onCreated={() => {
            setAdminExists(true);
            setPublicPage("login");
          }}
          onBackToLanding={() => setPublicPage("landing")}
          onLogin={() => setPublicPage("login")}
        />
      );
    }

    return (
      <LandingPage
        adminExists={adminExists}
        backendMessage={adminExists === null ? "Administrator setup status cannot be verified. Start the backend and PostgreSQL, then refresh." : ""}
        onLogin={() => {
          setAccessError("");
          setPublicPage("login");
        }}
        onInitialAdminRegistration={async () => {
          const exists = await checkInitialAdminExists();
          setAdminExists(exists);
          setPublicPage("registration");
        }}
      />
    );
  }

  const role = getRole(currentUser);

  return (
    <AppShell
      role={role}
      user={currentUser}
      currentPage={page}
      onNavigate={setPage}
      onLogout={async () => {
        await logout();
        setCurrentUser(null);
        setPage("dashboard");
        setPublicPage("landing");
      }}
    >
      {role === "ADMIN" ? renderAdminPage(page, currentUser, setCurrentUser) : renderEngineerPage(page, currentUser, setCurrentUser, {
        deploymentRequestId,
        onProceedToDeployment: (id) => {
          setDeploymentRequestId(id);
          setPage("chat");
        },
        onDeploymentRequestOpened: () => setDeploymentRequestId("")
      })}
    </AppShell>
  );
}

function getDefaultPage(user) {
  const role = getRole(user);
  return role === "ADMIN" ? "dashboard" : "chat";
}

function getRole(user) {
  return user?.role_code || user?.role;
}

function isActiveUser(user) {
  const status = user?.account_status || user?.accountStatus || "active";
  return status === "active";
}

function renderAdminPage(page, user, onUpdated) {
  if (page === "users") return <UserManagementPage />;
  if (page === "routers") return <RouterConnectionsPage />;
  if (page === "audit") return <AuditLogsPage />;
  if (page === "approvals") return <RequestListPage admin />;
  if (page === "account") return <AdminAccountSettingsPage user={user} onUpdated={onUpdated} />;
  return <AdminDashboard />;
}

function renderEngineerPage(page, user, onUpdated, deployment) {
  if (page === "account") return <EngineerAccountSettingsPage user={user} onUpdated={onUpdated} />;
  if (page === "help") return <HelpRulesPage />;
  if (page === "requests") return <RequestListPage onProceedToDeployment={deployment.onProceedToDeployment} />;
  return <ChatWorkspacePage deploymentRequestId={deployment.deploymentRequestId}
    onDeploymentRequestOpened={deployment.onDeploymentRequestOpened} />;
}
