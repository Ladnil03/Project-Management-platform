import {
  ChevronRight,
  FolderOpen,
  LockKeyhole,
  Plus,
  Users,
} from "lucide-react";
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

  const projects = projectsQuery.data?.items;
  return (
    <div className="page">
      <header className="page-header">
        <div>
          <h1>Projects</h1>
          <p>{activeOrg?.name}</p>
        </div>
        {canCreate && (
          <button
            onClick={() => setShowCreate((v) => !v)}
            aria-expanded={showCreate}
            className={showCreate ? "secondary" : "primary"}
          >
            {!showCreate && <Plus size={17} />}
            {showCreate ? "Cancel" : "New project"}
          </button>
        )}
      </header>
      {showCreate && (
        <form
          onSubmit={handleSubmit}
          className="bg-ice/70 rounded-xl p-4 sm:p-6 space-y-4"
        >
          <h2>Create project</h2>
          {error && (
            <div role="alert" className="notice error">
              {error}
            </div>
          )}
          <div className="grid gap-4 md:grid-cols-2">
            <label>
              Project name
              <input
                required
                autoFocus
                minLength={2}
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full mt-1.5"
              />
            </label>
            <label>
              Visibility
              <select
                value={visibility}
                onChange={(e) =>
                  setVisibility(e.target.value as "org" | "private")
                }
                className="w-full mt-1.5"
              >
                <option value="org">All organisation members</option>
                <option value="private">Private (project members only)</option>
              </select>
            </label>
          </div>
          <label>
            Description
            <textarea
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="mt-1.5 w-full"
            />
          </label>
          <button
            type="submit"
            disabled={createMutation.isPending}
            className="primary"
          >
            {createMutation.isPending ? "Creating…" : "Create project"}
          </button>
        </form>
      )}
      {projectsQuery.isLoading ? (
        <p role="status" className="text-muted">
          Loading projects…
        </p>
      ) : projectsQuery.isError ? (
        <p role="alert" className="notice error">
          Failed to load projects.{" "}
          <button
            className="text-link"
            onClick={() => void projectsQuery.refetch()}
          >
            Try again
          </button>
        </p>
      ) : !projects?.length ? (
        <div className="border-y border-line py-12 text-center">
          <FolderOpen className="mx-auto mb-3" size={26} />
          <h2>No projects yet</h2>
          <p className="mt-1 text-muted">
            {canCreate
              ? "Create your first project to start adding tasks."
              : "Ask a manager or admin to add you to a project."}
          </p>
        </div>
      ) : (
        <section
          aria-label="Project list"
          className="border-y border-line divide-y divide-line"
        >
          <div className="project-row hidden md:grid py-3 data-label">
            <span>Project</span>
            <span>Visibility</span>
            <span>Target date</span>
          </div>
          {projects.map((project) => {
            const restricted = project.visibility === "private";
            const Icon = restricted ? LockKeyhole : Users;
            return (
              <Link
                key={project.id}
                to={`/projects/${project.id}`}
                className="project-row grid group hover:bg-ice/70 py-4 sm:py-5"
              >
                <div className="max-md:col-span-2">
                  <h2 className="text-[15px] font-semibold tracking-[-0.01em]">
                    {project.name}
                  </h2>
                  {project.description && (
                    <p className="mt-1.5 text-muted leading-5 line-clamp-2">
                      {project.description}
                    </p>
                  )}
                </div>
                <span className="flex items-center gap-2 text-[13px]">
                  <Icon size={15} className="text-muted" />
                  {restricted ? "Private" : "Organisation"}
                </span>
                <span className="text-[13px] text-muted">
                  <span className="sr-only">Target date </span>
                  {project.target_end_date ? (
                    <time dateTime={project.target_end_date}>
                      {new Date(
                        project.target_end_date + "T00:00:00",
                      ).toLocaleDateString(undefined, {
                        day: "numeric",
                        month: "short",
                        year: "numeric",
                      })}
                    </time>
                  ) : (
                    "No target date"
                  )}
                </span>
                <ChevronRight
                  size={17}
                  className="text-muted group-hover:text-ink max-md:row-start-1 max-md:col-start-3"
                />
              </Link>
            );
          })}
        </section>
      )}
    </div>
  );
}
