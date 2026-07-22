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
import ManagementPlant from "./pages/admin/ManagementPlant";
import ManagementUsers from "./pages/admin/ManagementUsers";
import ManagementData from "./pages/admin/ManagementData";
import Reports from "./pages/admin/Reports";
import { AppShell, Sidebar, TopBar, useIsMobile, useIsTablet, type NavSection } from "./ui";

const COLLAPSE_KEY = "sidebar-collapsed";

/* Navigation is grouped by the four rhythms of an admin's day: look (Overview),
   work the records (Operations), configure (Admin). Predictions now lives as a
   tab inside the Dashboard, and Manual entry as a drawer inside Interventions —
   so the primary nav holds five links, not seven. Profile / Log out live in the
   sidebar footer menu. */
const ADMIN_SECTIONS: NavSection[] = [
  {
    label: "Overview",
    items: [
      { to: "/", label: "Dashboard", icon: "dashboard" },
      { to: "/assistant", label: "Assistant", icon: "chat" },
    ],
  },
  {
    label: "Operations",
    items: [
      { to: "/interventions", label: "Interventions", icon: "list" },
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

/** Routes that are data-dense (tables, dashboards, management) and should use
 * the wider content cap. Reading/typing pages (chat, forms, profile) stay narrow. */
function isWideRoute(pathname: string, isAdmin: boolean): boolean {
  if (!isAdmin) return pathname === "/history" || pathname === "/interventions";
  if (pathname === "/assistant" || pathname === "/profile") return false;
  return true; // dashboard, risk, interventions, reports, management/*
}

/** Breadcrumb for the current route, read off the nav tree itself, with the
 * nested Management sections and the Dashboard's Risk tab spelled out. */
function useBreadcrumb(sections: NavSection[]): string[] {
  const { pathname } = useLocation();
  if (pathname === "/profile") return ["Account", "Profile"];
  if (pathname === "/risk") return ["Overview", "Dashboard", "Risk"];
  if (pathname.startsWith("/management/")) {
    const leaf = pathname.split("/")[2] ?? "";
    const label = leaf.charAt(0).toUpperCase() + leaf.slice(1);
    return ["Admin", "Management", label];
  }
  for (const s of sections) {
    const item = s.items.find((i) => i.to === pathname);
    if (item) return [s.label, item.label];
  }
  return [];
}

function Shell() {
  const { user, loading, logout } = useAuth();
  const { pathname } = useLocation();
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
  const wide = isWideRoute(pathname, isAdmin);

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
      wide={wide}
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
            {/* Dashboard carries two tabs: Performance (/) and Risk (/risk). */}
            <Route path="/" element={<Dashboard tab="performance" />} />
            <Route path="/risk" element={<Dashboard tab="risk" />} />
            <Route path="/assistant" element={<Assistant />} />
            <Route path="/reports" element={<Reports />} />
            <Route path="/interventions" element={<History />} />
            {/* Management: a hub landing page + three nested sections. */}
            <Route path="/management" element={<Management />} />
            <Route path="/management/plant" element={<ManagementPlant />} />
            <Route path="/management/users" element={<ManagementUsers />} />
            <Route path="/management/data" element={<ManagementData />} />
            {/* Old URLs keep working */}
            <Route path="/predictions" element={<Navigate to="/risk" replace />} />
            <Route path="/manual" element={<Navigate to="/interventions" replace />} />
            <Route path="/history" element={<Navigate to="/interventions" replace />} />
            <Route path="/admin/dashboard" element={<Navigate to="/" replace />} />
            <Route path="/admin/targets" element={<Navigate to="/management/plant" replace />} />
            <Route path="/admin/catalogue" element={<Navigate to="/management/plant" replace />} />
            <Route path="/admin/failure-types" element={<Navigate to="/management/plant" replace />} />
            <Route path="/admin/users" element={<Navigate to="/management/users" replace />} />
            <Route path="/admin/import" element={<Navigate to="/management/data" replace />} />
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
