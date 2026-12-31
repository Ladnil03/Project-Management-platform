import { useWorkspaceEvents } from "../lib/jobs";
import { Link, Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../features/auth/AuthContext";

export function AppLayout() {
  const { user, orgs, activeOrg, setActiveOrgId, loading, logout } = useAuth();
  const location = useLocation();
  useWorkspaceEvents(activeOrg?.id);

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center text-sm text-slate-600">
        Loading workspace…
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  if (!activeOrg) {
    return <Navigate to="/onboarding" replace />;
  }

  const nav = [
    { label: "Projects", to: "/projects" },
    { label: "Skills & Availability", to: "/skills" },
    { label: "GitHub", to: "/github" },
    { label: "Analytics & Risks", to: "/analytics" },
    { label: "Team", to: "/team" },
    { label: "System Status", to: "/status" },
  ];

  return (
    <div className="min-h-screen bg-slate-50 text-slate-950 flex flex-col md:flex-row">
      <aside className="w-full md:w-64 bg-white border-b md:border-b-0 md:border-r border-slate-200 p-4 flex flex-col justify-between">
        <div className="space-y-5">
          <div className="flex items-center gap-2.5 px-2">
            <span className="rounded-md bg-indigo-700 text-white px-2 py-1 text-xs font-semibold">
              PM
            </span>
            <span className="font-semibold text-sm">Project Platform</span>
          </div>

          <div>
            <label
              htmlFor="org-switcher"
              className="block px-2 text-xs font-medium text-slate-500 uppercase tracking-wide"
            >
              Organisation
            </label>
            <select
              id="org-switcher"
              value={activeOrg.id}
              onChange={(e) => setActiveOrgId(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm font-medium"
            >
              {orgs.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name} ({o.role})
                </option>
              ))}
            </select>
          </div>

          <nav className="space-y-1">
            {nav.map((item) => {
              const active = location.pathname.startsWith(item.to);
              return (
                <Link
                  key={item.to}
                  to={item.to}
                  className={`block rounded-lg px-3 py-2 text-sm font-medium ${
                    active
                      ? "bg-indigo-50 text-indigo-700"
                      : "text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  {item.label}
                </Link>
              );
            })}
            <Link
              to="/onboarding"
              className="block rounded-lg px-3 py-2 text-xs font-medium text-slate-500 hover:bg-slate-100"
            >
              + New / Join Org
            </Link>
          </nav>
        </div>

        <div className="mt-6 border-t border-slate-200 pt-4 px-2 flex items-center justify-between gap-2">
          <div className="min-w-0">
            <p className="truncate text-sm font-medium text-slate-900">
              {user.full_name}
            </p>
            <p className="truncate text-xs text-slate-500">{user.email}</p>
          </div>
          <button
            onClick={() => void logout()}
            className="shrink-0 rounded-md border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
          >
            Sign out
          </button>
        </div>
      </aside>

      <main className="flex-1 p-6 md:p-8 max-w-7xl w-full mx-auto">
        <Outlet />
      </main>
    </div>
  );
}
