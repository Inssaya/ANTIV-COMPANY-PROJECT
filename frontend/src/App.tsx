import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth";
import Navbar, { type NavLinkDef } from "./components/Navbar";
import Login from "./pages/Login";
import Profile from "./pages/Profile";
import InterventionPage from "./pages/Intervention";
import History from "./pages/History";
import Dashboard from "./pages/admin/Dashboard";
import Management from "./pages/admin/Management";

function Shell() {
  const { user, loading, logout } = useAuth();

  if (loading) return <p style={{ padding: 24 }}>Loading…</p>;
  if (!user) return <Login />;

  const isAdmin = user.role === "admin";

  // Admin manages; technicians record. Each role lands on its main task at "/".
  const links: NavLinkDef[] = isAdmin
    ? [
        { to: "/", label: "Dashboard", icon: "dashboard" },
        { to: "/interventions", label: "Interventions", icon: "list" },
        { to: "/management", label: "Management", icon: "settings" },
        { to: "/profile", label: "Profile", icon: "user" },
      ]
    : [
        { to: "/", label: "Intervention", icon: "wrench" },
        { to: "/history", label: "History", icon: "clock" },
        { to: "/profile", label: "Profile", icon: "user" },
      ];

  const userSub = [user.role, user.matricule ? `matricule ${user.matricule}` : ""].filter(Boolean).join(" · ");

  return (
    <div className="layout">
      <Navbar links={links} userName={user.full_name} userSub={userSub} onLogout={logout} />

      <main className="main">
        <Routes>
          <Route path="/profile" element={<Profile />} />
          {isAdmin ? (
            <>
              <Route path="/" element={<Dashboard />} />
              <Route path="/interventions" element={<History />} />
              <Route path="/management" element={<Management />} />
              {/* Old URLs keep working */}
              <Route path="/history" element={<Navigate to="/interventions" replace />} />
              <Route path="/admin/dashboard" element={<Navigate to="/" replace />} />
              <Route path="/admin/targets" element={<Navigate to="/management?tab=targets" replace />} />
              <Route path="/admin/catalogue" element={<Navigate to="/management?tab=catalogue" replace />} />
              <Route path="/admin/failure-types" element={<Navigate to="/management?tab=failure-types" replace />} />
              <Route path="/admin/users" element={<Navigate to="/management?tab=users" replace />} />
              <Route path="/admin/import" element={<Navigate to="/management?tab=import" replace />} />
            </>
          ) : (
            <>
              <Route path="/" element={<InterventionPage />} />
              <Route path="/history" element={<History />} />
            </>
          )}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </div>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Shell />
      </BrowserRouter>
    </AuthProvider>
  );
}
