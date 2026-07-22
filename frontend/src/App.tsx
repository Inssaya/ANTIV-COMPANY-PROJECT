import { useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth";
import TakeoverBanner from "./components/TakeoverBanner";
import Login from "./pages/Login";
import Profile from "./pages/Profile";
import InterventionPage from "./pages/Intervention";
import ManualEntry from "./pages/ManualEntry";
import History from "./pages/History";
import Assistant from "./pages/admin/Assistant";
import Dashboard from "./pages/admin/Dashboard";
import Management from "./pages/admin/Management";
import Predictions from "./pages/admin/Predictions";
import Reports from "./pages/admin/Reports";
import { AppShell, Sidebar, TopBar, useIsMobile, useIsTablet, type NavSection } from "./ui";

const COLLAPSE_KEY = "sidebar-collapsed";

/* Navigation is grouped by what the work actually is, not by permission level.
   Profile and Log out live in the sidebar's footer user menu, which frees a
   nav slot and keeps the primary links to the daily tasks. */
const ADMIN_SECTIONS: NavSection[] = [
  {
    label: "Workspace",
    items: [
      { to: "/", label: "Dashboard", icon: "dashboard" },
      { to: "/predictions", label: "Predictions", icon: "pulse" },
      { to: "/assistant", label: "Assistant", icon: "chat" },
    ],
  },
  {
    label: "Operations",
    items: [
      { to: "/interventions", label: "Interventions", icon: "list" },
      { to: "/manual", label: "Manual entry", icon: "edit" },
      { to: "/reports", label: "Reports", icon: "doc" },
    ],
  },
  {
    label: "Admin",
    items: [{ to: "/management", label: "Management", icon: "settings" }],
  },
];

const TECH_SECTIONS: NavSection[] = [
  {
    label: "Work",
    items: [
      { to: "/", label: "Intervention", icon: "wrench" },
      { to: "/manual", label: "Manual entry", icon: "edit" },
    ],
  },
  {
    label: "Record",
    items: [{ to: "/history", label: "History", icon: "clock" }],
  },
];

/** Breadcrumb for the current route, read off the nav tree itself. */
function useBreadcrumb(sections: NavSection[]): string[] {
  const { pathname } = useLocation();
  if (pathname === "/profile") return ["Account", "Profile"];
  for (const s of sections) {
    const item = s.items.find((i) => i.to === pathname);
    if (item) return [s.label, item.label];
  }
  return [];
}

function Shell() {
  const { user, loading, logout } = useAuth();
  const isMobile = useIsMobile();
  const isTablet = useIsTablet();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [userCollapsed, setUserCollapsed] = useState(
    () => localStorage.getItem(COLLAPSE_KEY) === "1",
  );

  useEffect(() => {
    localStorage.setItem(COLLAPSE_KEY, userCollapsed ? "1" : "0");
  }, [userCollapsed]);

  const isAdmin = user?.role === "admin";
  const sections = isAdmin ? ADMIN_SECTIONS : TECH_SECTIONS;
  const breadcrumb = useBreadcrumb(sections);

  if (loading) return <p className="page">Loading…</p>;
  if (!user) return <Login />;

  const userSub = [user.role, user.matricule ? `matricule ${user.matricule}` : ""]
    .filter(Boolean)
    .join(" · ");
  const initials = user.full_name
    .split(/\s+/)
    .slice(0, 2)
    .map((s) => s[0]?.toUpperCase())
    .join("");

  // Below `lg` the rail is forced (no room to expand); below `md` it's a drawer.
  const collapsed = isTablet && !isMobile ? true : userCollapsed;

  const sidebarProps = {
    sections,
    userName: user.full_name,
    userSub,
    initials,
    onLogout: logout,
  };

  return (
    <AppShell
      sidebar={
        <>
          <Sidebar
            {...sidebarProps}
            collapsed={isMobile ? false : collapsed}
            onToggleCollapse={isTablet ? undefined : () => setUserCollapsed((c) => !c)}
          />
          {isMobile && drawerOpen && (
            <>
              <div className="drawer-backdrop" onClick={() => setDrawerOpen(false)} />
              <Sidebar {...sidebarProps} collapsed={false} drawer onNavigate={() => setDrawerOpen(false)} />
            </>
          )}
        </>
      }
      topbar={
        <TopBar
          breadcrumb={breadcrumb}
          onOpenMenu={isMobile ? () => setDrawerOpen(true) : undefined}
        />
      }
    >
      {/* Technicians see paused interventions waiting to be taken over. */}
      {!isAdmin && <TakeoverBanner />}
      <Routes>
        <Route path="/profile" element={<Profile />} />
        {isAdmin ? (
          <>
            <Route path="/" element={<Dashboard />} />
            <Route path="/predictions" element={<Predictions />} />
            <Route path="/assistant" element={<Assistant />} />
            <Route path="/reports" element={<Reports />} />
            <Route path="/interventions" element={<History />} />
            <Route path="/manual" element={<ManualEntry />} />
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
            <Route path="/manual" element={<ManualEntry />} />
            <Route path="/history" element={<History />} />
          </>
        )}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AppShell>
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
