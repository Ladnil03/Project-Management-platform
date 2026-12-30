import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, apiFetch } from "../../lib/api";
import { useAuth } from "../auth/AuthContext";

interface Installation {
  id: string;
  installation_id: number;
  account_login: string;
  status: "active" | "disconnected";
}

interface Repository {
  id: string;
  project_id: string | null;
  full_name: string;
  is_selected: boolean;
  suggested_skills: string[];
}

interface ProjectOption {
  id: string;
  name: string;
}

export function GitHubIntegrationPage() {
  const { activeOrg } = useAuth();
  const qc = useQueryClient();
  const [instId, setInstId] = useState("");
  const [accountLogin, setAccountLogin] = useState("");
  const [error, setError] = useState<string | null>(null);

  const isAdmin = activeOrg?.role === "owner" || activeOrg?.role === "admin";
  const canManage = isAdmin || activeOrg?.role === "manager";

  const installsQ = useQuery({
    queryKey: ["gh-installs", activeOrg?.id],
    enabled: Boolean(activeOrg),
    queryFn: () =>
      apiFetch<Installation[]>(
        `/api/v1/orgs/${activeOrg!.id}/github/installations`,
      ),
  });

  const reposQ = useQuery({
    queryKey: ["gh-repos", activeOrg?.id],
    enabled: Boolean(activeOrg),
    queryFn: () =>
      apiFetch<Repository[]>(
        `/api/v1/orgs/${activeOrg!.id}/github/repositories`,
      ),
  });

  const projectsQ = useQuery({
    queryKey: ["projects", activeOrg?.id],
    enabled: Boolean(activeOrg),
    queryFn: () =>
      apiFetch<{ items: ProjectOption[] }>(
        `/api/v1/orgs/${activeOrg!.id}/projects`,
      ),
  });

  const connectMut = useMutation({
    mutationFn: () =>
      apiFetch(`/api/v1/orgs/${activeOrg!.id}/github/installations`, {
        method: "POST",
        body: JSON.stringify({
          installation_id: Number(instId),
          account_login: accountLogin,
        }),
      }),
    onSuccess: () => {
      setInstId("");
      setAccountLogin("");
      setError(null);
      void qc.invalidateQueries({ queryKey: ["gh-installs", activeOrg?.id] });
      void qc.invalidateQueries({ queryKey: ["gh-repos", activeOrg?.id] });
    },
    onError: (e) =>
      setError(e instanceof ApiError ? e.message : "Failed to connect."),
  });

  const disconnectMut = useMutation({
    mutationFn: (id: string) =>
      apiFetch(`/api/v1/orgs/${activeOrg!.id}/github/installations/${id}`, {
        method: "DELETE",
      }),
    onSuccess: () =>
      void qc.invalidateQueries({ queryKey: ["gh-installs", activeOrg?.id] }),
  });

  const updateRepoMut = useMutation({
    mutationFn: (vars: {
      repoId: string;
      projectId?: string | null;
      skills?: string[];
    }) =>
      apiFetch(
        `/api/v1/orgs/${activeOrg!.id}/github/repositories/${vars.repoId}`,
        {
          method: "PATCH",
          body: JSON.stringify({
            project_id: vars.projectId,
            suggested_skills: vars.skills,
          }),
        },
      ),
    onSuccess: () =>
      void qc.invalidateQueries({ queryKey: ["gh-repos", activeOrg?.id] }),
  });

  function handleConnect(e: FormEvent) {
    e.preventDefault();
    connectMut.mutate();
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">
          GitHub Integration
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Connect your least-privilege GitHub App to sync issues, PR
          cycle-times, and editable repository skill suggestions.
        </p>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
        >
          {error}
        </div>
      )}

      {isAdmin && (
        <form
          onSubmit={handleConnect}
          className="rounded-xl border border-slate-200 bg-white p-5 space-y-3"
        >
          <h2 className="font-medium text-slate-900">
            Connect GitHub App Installation
          </h2>
          <div className="flex flex-wrap gap-3">
            <input
              type="number"
              required
              min="1"
              placeholder="Installation ID"
              value={instId}
              onChange={(e) => setInstId(e.target.value)}
              className="w-44 rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              type="text"
              required
              placeholder="GitHub org/account login"
              value={accountLogin}
              onChange={(e) => setAccountLogin(e.target.value)}
              className="flex-1 min-w-48 rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <button
              type="submit"
              className="rounded-lg bg-indigo-700 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-800"
            >
              Connect
            </button>
          </div>
        </form>
      )}

      <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
        <h2 className="font-medium text-slate-900">Installations</h2>
        {installsQ.data?.length === 0 ? (
          <p className="text-sm text-slate-500">No GitHub installations yet.</p>
        ) : (
          <div className="divide-y divide-slate-200 text-sm">
            {installsQ.data?.map((inst) => (
              <div
                key={inst.id}
                className="py-2.5 flex items-center justify-between"
              >
                <div>
                  <span className="font-medium">{inst.account_login}</span>{" "}
                  <span className="text-xs text-slate-500">
                    (#{inst.installation_id})
                  </span>
                </div>
                <div className="flex items-center gap-3">
                  <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs capitalize">
                    {inst.status}
                  </span>
                  {isAdmin && inst.status === "active" && (
                    <button
                      onClick={() => disconnectMut.mutate(inst.id)}
                      className="text-xs text-red-600 hover:underline"
                    >
                      Disconnect
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
        <h2 className="font-medium text-slate-900">
          Repositories & Editable Skill Suggestions
        </h2>
        {reposQ.data?.length === 0 ? (
          <p className="text-sm text-slate-500">No repositories synced yet.</p>
        ) : (
          <div className="divide-y divide-slate-200 text-sm">
            {reposQ.data?.map((repo) => (
              <div
                key={repo.id}
                className="py-3 flex flex-wrap items-center justify-between gap-3"
              >
                <div>
                  <p className="font-medium text-slate-900">{repo.full_name}</p>
                  <p className="text-xs text-slate-500">
                    Skills: {repo.suggested_skills.join(", ") || "None"}
                  </p>
                </div>
                {canManage && (
                  <div className="flex items-center gap-2">
                    <select
                      value={repo.project_id ?? ""}
                      onChange={(e) =>
                        updateRepoMut.mutate({
                          repoId: repo.id,
                          projectId: e.target.value || null,
                        })
                      }
                      className="rounded border border-slate-300 px-2.5 py-1.5 text-xs"
                    >
                      <option value="">Link to project…</option>
                      {projectsQ.data?.items.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name}
                        </option>
                      ))}
                    </select>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
