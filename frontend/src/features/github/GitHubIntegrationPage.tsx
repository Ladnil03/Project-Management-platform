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
  const canManage = isAdmin;

  const installsQ = useQuery({
    queryKey: ["gh-installs", activeOrg?.id],
    enabled: isAdmin,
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
    <div className="page max-w-5xl">
      <header className="page-header">
        <div>
          <h1>GitHub</h1>
          <p>
            Link repositories to projects to track issues and pull requests.
          </p>
        </div>
      </header>
      {error && (
        <p role="alert" className="notice error">
          {error}
        </p>
      )}
      {isAdmin && (
        <>
          <form onSubmit={handleConnect} className="space-y-4">
            <h2>Connect a GitHub App</h2>
            <div className="form-strip max-w-3xl">
              <label className="sm:w-44 max-sm:w-full">
                Installation ID
                <input
                  type="number"
                  required
                  min="1"
                  value={instId}
                  onChange={(e) => setInstId(e.target.value)}
                />
              </label>
              <label className="grow max-sm:basis-full">
                GitHub account or organisation
                <input
                  required
                  value={accountLogin}
                  onChange={(e) => setAccountLogin(e.target.value)}
                />
              </label>
              <button
                type="submit"
                disabled={connectMut.isPending}
                className="primary"
              >
                {connectMut.isPending ? "Connecting…" : "Connect"}
              </button>
            </div>
          </form>
          <section className="section">
            <h2>Installations</h2>
            {disconnectMut.isError && (
              <p className="notice error" role="alert">
                Could not disconnect this installation. Try again.
              </p>
            )}
            {installsQ.isLoading ? (
              <p className="text-muted">Loading installations…</p>
            ) : installsQ.isError ? (
              <p role="alert" className="notice error">
                Could not load installations.
              </p>
            ) : !installsQ.data?.length ? (
              <p className="text-muted">No installations connected.</p>
            ) : (
              <ul className="divide-y divide-line">
                {installsQ.data.map((inst) => (
                  <li
                    key={inst.id}
                    className="flex flex-wrap py-3 gap-3 items-center justify-between"
                  >
                    <div>
                      <span className="font-medium">{inst.account_login}</span>{" "}
                      <span className="text-muted font-mono text-xs">
                        #{inst.installation_id}
                      </span>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="tag capitalize">{inst.status}</span>
                      {inst.status === "active" && (
                        <button
                          className="quiet text-danger"
                          disabled={disconnectMut.isPending}
                          onClick={() => {
                            if (
                              window.confirm(
                                `Disconnect ${inst.account_login} from this organisation?`,
                              )
                            )
                              disconnectMut.mutate(inst.id);
                          }}
                        >
                          Disconnect
                        </button>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
      <section className="section">
        <h2>Repositories</h2>
        {updateRepoMut.isError && (
          <p className="notice error" role="alert">
            Could not update the project link. Try again.
          </p>
        )}
        {reposQ.isLoading ? (
          <p className="text-muted">Loading repositories…</p>
        ) : reposQ.isError ? (
          <p role="alert" className="notice error">
            Could not load repositories.
          </p>
        ) : !reposQ.data?.length ? (
          <p className="text-muted">No repositories synced yet.</p>
        ) : (
          <ul className="divide-y divide-line">
            {reposQ.data.map((repo) => (
              <li
                key={repo.id}
                className="py-3 flex flex-wrap items-center justify-between gap-3"
              >
                <div>
                  <p className="font-medium">{repo.full_name}</p>
                  <p className="text-[13px] text-muted">
                    Suggested skills ·{" "}
                    {repo.suggested_skills.join(", ") || "None"}
                  </p>
                </div>
                {canManage && (
                  <select
                    aria-label={`Project for ${repo.full_name}`}
                    className="w-64 max-sm:w-full"
                    value={repo.project_id ?? ""}
                    onChange={(e) =>
                      updateRepoMut.mutate({
                        repoId: repo.id,
                        projectId: e.target.value || null,
                      })
                    }
                  >
                    <option value="">Link to project…</option>
                    {projectsQ.data?.items.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name}
                      </option>
                    ))}
                  </select>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
