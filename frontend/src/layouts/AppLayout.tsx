import { useEffect, useState } from "react";
import { Link, Navigate, NavLink, Outlet, useLocation } from "react-router-dom";
import {
  Activity,
  ChartNoAxesCombined,
  ChevronsUpDown,
  Clock3,
  FolderKanban,
  GitFork,
  LogOut,
  Menu,
  Plus,
  Users,
} from "lucide-react";
import { useWorkspaceEvents } from "../lib/jobs";
import { useAuth } from "../features/auth/AuthContext";
import { Avatar, Brand } from "../components/Identity";
import { Panel } from "../components/ui/Panel";

const nav = [
  { label: "Projects", to: "/projects", icon: FolderKanban },
  { label: "Team", to: "/team", icon: Users },
  { label: "Skills & availability", to: "/skills", icon: Clock3 },
  { label: "Analytics & risks", to: "/analytics", icon: ChartNoAxesCombined },
  { label: "GitHub", to: "/github", icon: GitFork },
  { label: "System status", to: "/status", icon: Activity },
];

export function AppLayout() {
  const { user, orgs, activeOrg, setActiveOrgId, loading, logout } = useAuth();
  const { pathname } = useLocation();
  const [menu, setMenu] = useState(false);
  useWorkspaceEvents(activeOrg?.id);
  useEffect(() => {
    setMenu(false);
  }, [pathname]);
  if (loading)
    return (
      <p role="status" className="grid min-h-dvh place-items-center text-muted">
        Loading workspace…
      </p>
    );
  if (!user) return <Navigate to="/login" replace />;
  if (!activeOrg) return <Navigate to="/onboarding" replace />;

  const navigation = (
    <div className="flex flex-col min-h-full min-w-0">
      <label className="relative min-w-0">
        <span className="sr-only">Organisation</span>
        <select
          value={activeOrg.id}
          onChange={(e) => {
            setActiveOrgId(e.target.value);
            setMenu(false);
          }}
          className="block appearance-none w-full pr-8 truncate font-medium text-[13px] border-ink/20"
        >
          {orgs.map((o) => (
            <option key={o.id} value={o.id}>
              {o.name} ({o.role})
            </option>
          ))}
        </select>
        <ChevronsUpDown
          size={16}
          className="absolute right-2 top-1/2 -translate-y-1/2 pointer-events-none"
        />
      </label>
      <nav aria-label="Workspace" className="mt-6 space-y-1">
        {nav.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            onClick={() => setMenu(false)}
            className="flex items-center gap-3 min-h-11 lg:min-h-10 rounded-md px-3 font-medium text-ink/80 hover:bg-ice aria-[current=page]:bg-ice aria-[current=page]:text-ink aria-[current=page]:shadow-[inset_3px_0_var(--color-accent)]"
          >
            <Icon size={17} />
            {label}
          </NavLink>
        ))}
      </nav>
      <div className="mt-4 mb-8 border-t border-line pt-3">
        <Link to="/onboarding" className="quiet text-[13px] px-1.5">
          <Plus size={16} />
          Create or join organisation
        </Link>
      </div>
      <div className="mt-auto pt-4 border-t border-line flex items-center gap-2.5">
        <Avatar name={user.full_name} />
        <div className="min-w-0">
          <p className="truncate font-medium" title={user.full_name}>
            {user.full_name}
          </p>
          <p className="truncate text-xs text-muted" title={user.email}>
            {user.email}
          </p>
        </div>
        <button
          onClick={() => void logout()}
          aria-label="Sign out"
          title="Sign out"
          className="icon-button ml-auto -mr-1"
        >
          <LogOut size={17} />
        </button>
      </div>
    </div>
  );
  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[244px_minmax(0,1fr)]">
      <a
        href="#content"
        className="sr-only focus:not-sr-only focus:fixed focus:z-30 bg-white"
      >
        Skip to content
      </a>
      <aside className="hidden lg:flex flex-col sticky top-0 h-dvh overflow-y-auto border-r border-line bg-ice/40 px-4 py-5">
        <div className="px-2 mt-1 mb-7">
          <Brand />
        </div>
        <div className="grow grid grid-cols-1 min-w-0">{navigation}</div>
      </aside>
      <header className="lg:hidden border-b border-line h-15 px-4 sm:px-7 flex justify-between items-center">
        <Brand />
        <button
          aria-label="Open navigation"
          className="icon-button -mr-2"
          onClick={() => setMenu(true)}
        >
          <Menu size={22} />
        </button>
      </header>
      {menu && (
        <Panel title="Workspace" side="left" onClose={() => setMenu(false)}>
          {navigation}
        </Panel>
      )}
      <main
        id="content"
        key={activeOrg.id}
        className="min-w-0 w-full max-w-[1440px] mx-auto px-4 py-6 sm:p-8 xl:p-10 2xl:p-12"
      >
        <Outlet />
      </main>
    </div>
  );
}
