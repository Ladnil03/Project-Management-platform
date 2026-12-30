import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, apiFetch } from "../../lib/api";
import { useAuth } from "../auth/AuthContext";

export interface Project {
  id: string;
  org_id: string;
  name: string;
  description: string;
  status: string;
  visibility: "org" | "private";
  start_date: string | null;
  target_end_date: string | null;
  created_at: string;
}

interface ProjectListResponse {
  items: Project[];
  total: number;
}

export function ProjectsPage() {
  const { activeOrg } = useAuth();
  const queryClient = useQueryClient();
  const [showCreate, setShowCreate] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [visibility, setVisibility] = useState<"org" | "private">("org");
  const [error, setError] = useState<string | null>(null);

  const canCreate =
    activeOrg?.role === "owner" ||
    activeOrg?.role === "admin" ||
    activeOrg?.role === "manager";

  const projectsQuery = useQuery({
    queryKey: ["projects", activeOrg?.id],
    enabled: Boolean(activeOrg),
    queryFn: () =>
      apiFetch<ProjectListResponse>(`/api/v1/orgs/${activeOrg!.id}/projects`),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiFetch<Project>(`/api/v1/orgs/${activeOrg!.id}/projects`, {
        method: "POST",
        body: JSON.stringify({ name, description, visibility }),
      }),
    onSuccess: () => {
      setName("");
      setDescription("");
      setVisibility("org");
      setShowCreate(false);
      setError(null);
      void queryClient.invalidateQueries({
        queryKey: ["projects", activeOrg?.id],
      });
    },
    onError: (err) => {
      setError(
        err instanceof ApiError ? err.message : "Failed to create project.",
      );
    },
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    createMutation.mutate();
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Projects</h1>
          <p className="mt-1 text-sm text-slate-600">
            Active projects in {activeOrg?.name}.
          </p>
        </div>
        {canCreate && (
          <button
            onClick={() => setShowCreate((v) => !v)}
            className="rounded-lg bg-indigo-700 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-800"
          >
            {showCreate ? "Cancel" : "New project"}
          </button>
        )}
      </div>

      {showCreate && (
        <form
          onSubmit={handleSubmit}
          className="rounded-xl border border-slate-200 bg-white p-5 space-y-4"
        >
          <h2 className="font-medium text-slate-900">Create project</h2>
          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
              {error}
            </div>
          )}
          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <label
                htmlFor="proj_name"
                className="block text-sm font-medium text-slate-700"
              >
                Project name
              </label>
              <input
                id="proj_name"
                type="text"
                required
                minLength={2}
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label
                htmlFor="proj_vis"
                className="block text-sm font-medium text-slate-700"
              >
                Visibility
              </label>
              <select
                id="proj_vis"
                value={visibility}
                onChange={(e) =>
                  setVisibility(e.target.value as "org" | "private")
                }
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="org">All organisation members</option>
                <option value="private">Private (project members only)</option>
              </select>
            </div>
          </div>
          <div>
            <label
              htmlFor="proj_desc"
              className="block text-sm font-medium text-slate-700"
            >
              Description
            </label>
            <textarea
              id="proj_desc"
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <button
            type="submit"
            disabled={createMutation.isPending}
            className="rounded-lg bg-indigo-700 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-800 disabled:opacity-50"
          >
            {createMutation.isPending ? "Creating…" : "Create project"}
          </button>
        </form>
      )}

      {projectsQuery.isLoading ? (
        <p className="text-sm text-slate-500">Loading projects…</p>
      ) : projectsQuery.isError ? (
        <p className="text-sm text-red-600">Failed to load projects.</p>
      ) : projectsQuery.data?.items.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center">
          <p className="text-sm font-medium text-slate-900">No projects yet</p>
          <p className="mt-1 text-sm text-slate-500">
            {canCreate
              ? "Create your first project to start tracking tasks."
              : "Ask a manager or admin to create or add you to a project."}
          </p>
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {projectsQuery.data?.items.map((project) => (
            <Link
              key={project.id}
              to={`/projects/${project.id}`}
              className="block rounded-xl border border-slate-200 bg-white p-5 hover:border-indigo-300 transition-colors"
            >
              <div className="flex items-start justify-between gap-2">
                <h2 className="font-semibold text-slate-900">{project.name}</h2>
                <span className="shrink-0 rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700 capitalize">
                  {project.visibility === "private" ? "Private" : "Org"}
                </span>
              </div>
              <p className="mt-2 line-clamp-2 text-sm text-slate-600">
                {project.description || "No description provided."}
              </p>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
