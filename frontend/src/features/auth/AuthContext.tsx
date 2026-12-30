import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import {
  apiFetch,
  refreshSession,
  registerTokenListener,
  setAccessToken,
} from "../../lib/api";

import { queryClient } from "../../lib/queryClient";

export interface User {
  id: string;
  email: string;
  full_name: string;
  timezone: string;
}

export interface Org {
  id: string;
  name: string;
  slug: string;
  timezone: string;
  role: "owner" | "admin" | "manager" | "member";
  membership_id: string;
}

interface AuthResponse {
  access_token: string;
  user: User;
}

interface AuthContextValue {
  user: User | null;
  orgs: Org[];
  activeOrg: Org | null;
  loading: boolean;
  setActiveOrgId: (orgId: string) => void;
  login: (email: string, password: string) => Promise<void>;
  register: (
    email: string,
    password: string,
    fullName: string,
  ) => Promise<void>;
  logout: () => Promise<void>;
  refreshOrgs: () => Promise<Org[]>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [orgs, setOrgs] = useState<Org[]>([]);
  const [activeOrgId, setActiveOrgIdState] = useState<string | null>(() =>
    localStorage.getItem("pm_active_org_id"),
  );
  const [loading, setLoading] = useState(true);

  const setActiveOrgId = useCallback((orgId: string) => {
    localStorage.setItem("pm_active_org_id", orgId);
    setActiveOrgIdState(orgId);
  }, []);

  const refreshOrgs = useCallback(async (): Promise<Org[]> => {
    const list = await apiFetch<Org[]>("/api/v1/orgs");
    setOrgs(list);
    if (list.length > 0) {
      const saved = localStorage.getItem("pm_active_org_id");
      const found = list.find((o) => o.id === saved);
      setActiveOrgId(found ? found.id : list[0].id);
    }
    return list;
  }, [setActiveOrgId]);

  useEffect(() => {
    let active = true;
    const unsubscribe = registerTokenListener((tok) => {
      if (!tok) {
        queryClient.clear();
        setUser(null);
        setOrgs([]);
      }
    });
    async function bootstrap() {
      try {
        const data = await refreshSession();
        if (!active || !data) return;
        setUser(data.user);
        await refreshOrgs();
      } catch {
        if (!active) return;
        setAccessToken(null);
        setUser(null);
      } finally {
        if (active) setLoading(false);
      }
    }
    void bootstrap();
    return () => {
      active = false;
      unsubscribe();
    };
  }, [refreshOrgs]);

  const login = useCallback(
    async (email: string, password: string) => {
      const data = await apiFetch<AuthResponse>("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      queryClient.clear();
      setAccessToken(data.access_token);
      setUser(data.user);
      await refreshOrgs();
    },
    [refreshOrgs],
  );

  const register = useCallback(
    async (email: string, password: string, fullName: string) => {
      const data = await apiFetch<AuthResponse>("/api/v1/auth/register", {
        method: "POST",
        body: JSON.stringify({ email, password, full_name: fullName }),
      });
      queryClient.clear();
      setAccessToken(data.access_token);
      setUser(data.user);
      await refreshOrgs();
    },
    [refreshOrgs],
  );

  const logout = useCallback(async () => {
    try {
      await apiFetch("/api/v1/auth/logout", { method: "POST" });
    } finally {
      setAccessToken(null);
      setUser(null);
      setOrgs([]);
      queryClient.clear();
      localStorage.removeItem("pm_active_org_id");
    }
  }, []);

  const activeOrg = orgs.find((o) => o.id === activeOrgId) ?? orgs[0] ?? null;

  return (
    <AuthContext.Provider
      value={{
        user,
        orgs,
        activeOrg,
        loading,
        setActiveOrgId,
        login,
        register,
        logout,
        refreshOrgs,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
