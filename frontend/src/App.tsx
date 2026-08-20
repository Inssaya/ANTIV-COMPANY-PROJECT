// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth";
import TakeoverBanner from "./components/TakeoverBanner";
import VerifyAccountPrompt from "./components/VerifyAccountPrompt";
import Login from "./pages/Login";
import Profile from "./pages/Profile";
import InterventionPage from "./pages/Intervention";
import ManualEntry from "./pages/ManualEntry";
import History from "./pages/History";
import Assistant from "./pages/admin/Assistant";
import Dashboard from "./pages/admin/Dashboard";
import Management from "./pages/admin/Management";
import { LangProvider } from "./i18n";
import { Dock, ThemeProvider, type DockItemDef } from "./ui";

/* One console, one dock. Navigation is a floating instrument panel at the
   bottom of the screen — there are no chrome bars, so the page owns the whole
   canvas and announces itself with its own header. */
const ADMIN_ITEMS: DockItemDef[] = [
  { to: "/", labelId: "nav.board", icon: "dashboard", match: ["/risk"] },
  { to: "/assistant", labelId: "nav.assist", icon: "chat" },
  { to: "/interventions", labelId: "nav.log", icon: "list" },
  { to: "/management", labelId: "nav.manage", icon: "settings", match: ["/management/*"] },
];

const TECH_ITEMS: DockItemDef[] = [
  { to: "/", labelId: "nav.repair", icon: "wrench" },
  { to: "/manual", labelId: "nav.manual", icon: "edit" },
  { to: "/history", labelId: "nav.history", icon: "clock" },
];

/** Data-dense routes get the wide column; reading/typing pages stay narrow. */
function isWideRoute(pathname: string, isAdmin: boolean): boolean {
  if (!isAdmin) return pathname === "/history";
  if (pathname === "/assistant" || pathname === "/profile") return false;
  return true; // board, risk, log, reports, management/*
}

function Shell() {
  const { user, loading, logout } = useAuth();
  const { pathname } = useLocation();

  if (loading) {
    return (
      <main className="page" style={{ justifyContent: "center", alignItems: "center" }}>
        <span className="kicker">Connecting…</span>
      </main>
    );
  }
  if (!user) return <Login />;

  const isAdmin = user.role === "admin";
  const items = isAdmin ? ADMIN_ITEMS : TECH_ITEMS;
  const wide = isWideRoute(pathname, isAdmin);

  const userSub = [user.role, user.matricule ? `mat ${user.matricule}` : ""]
    .filter(Boolean)
    .join(" · ");
  const initials = user.full_name
    .split(/\s+/)
    .slice(0, 2)
    .map((s) => s[0]?.toUpperCase())
    .join("");

  return (
    <>
      <VerifyAccountPrompt />
      <main className={wide ? "page wide" : "page"}>
        {/* Technicians see paused interventions waiting to be taken over. */}
        {!isAdmin && <TakeoverBanner />}
        <Routes>
          <Route path="/profile" element={<Profile />} />
          {isAdmin ? (
            <>
              {/* Board carries two faces: Performance (/) and Risk (/risk). */}
              <Route path="/" element={<Dashboard tab="performance" />} />
              <Route path="/risk" element={<Dashboard tab="risk" />} />
              <Route path="/assistant" element={<Assistant />} />
              <Route path="/interventions" element={<History />} />
              {/* Management hosts everything administrative — including Reports. */}
              <Route path="/management" element={<Management section="plant" />} />
              <Route path="/management/users" element={<Management section="users" />} />
              <Route path="/management/data" element={<Management section="data" />} />
              <Route path="/management/reports" element={<Management section="reports" />} />
              <Route path="/management/*" element={<Navigate to="/management" replace />} />
              <Route path="/reports" element={<Navigate to="/management/reports" replace />} />
              {/* Old URLs keep working */}
              <Route path="/predictions" element={<Navigate to="/risk" replace />} />
              <Route path="/manual" element={<Navigate to="/interventions" replace />} />
              <Route path="/history" element={<Navigate to="/interventions" replace />} />
              <Route path="/admin/dashboard" element={<Navigate to="/" replace />} />
              <Route path="/admin/*" element={<Navigate to="/management" replace />} />
            </>
          ) : (
            <>
              <Route path="/" element={<InterventionPage />} />
              <Route path="/manual" element={<ManualEntry />} />
              <Route path="/history" element={<History />} />
            </>
          )}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>

      <Dock
        items={items}
        userName={user.full_name}
        userSub={userSub}
        initials={initials}
        onLogout={logout}
      />
    </>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <LangProvider>
        <AuthProvider>
          <BrowserRouter>
            <Shell />
          </BrowserRouter>
        </AuthProvider>
      </LangProvider>
    </ThemeProvider>
  );
}
