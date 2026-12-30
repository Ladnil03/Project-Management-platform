import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, apiFetch } from "../../lib/api";
import { AiDecomposeModal } from "../ai/AiDecomposeModal";
import { useAuth } from "../auth/AuthContext";
import type { Project } from "./ProjectsPage";

type TaskStatus = "todo" | "in_progress" | "in_review" | "done";
type TaskPriority = "low" | "medium" | "high" | "urgent";

interface Assignee {
  membership_id: string;
  user_id: string;
  full_name: string;
  email: string;
}

interface Task {
  id: string;
  title: string;
  description: string;
  status: TaskStatus;
  priority: TaskPriority;
  estimated_hours: number;
  assignees: Assignee[];
  predecessor_ids: string[];
}

interface TaskListResponse {
  items: Task[];
  total: number;
}

interface OrgMember {
  membership_id: string;
  full_name: string;
  email: string;
  role: string;
}

interface ActivityItem {
  id: string;
  action: string;
  entity_type: string;
  details: Record<string, unknown>;
  created_at: string;
}

const COLUMNS: { key: TaskStatus; label: string }[] = [
  { key: "todo", label: "To Do" },
  { key: "in_progress", label: "In Progress" },
  { key: "in_review", label: "In Review" },
  { key: "done", label: "Done" },
];

const PRIORITY_STYLES: Record<TaskPriority, string> = {
  low: "bg-slate-100 text-slate-700",
  medium: "bg-sky-50 text-sky-700",
  high: "bg-amber-50 text-amber-800",
  urgent: "bg-red-50 text-red-700",
};

export function ProjectDetailPage() {
  const { projectId } = useParams<{ projectId: string }>();
  const { activeOrg } = useAuth();
  const queryClient = useQueryClient();

  const [tab, setTab] = useState<"board" | "activity">("board");
  const [newTitle, setNewTitle] = useState("");
  const [newPriority, setNewPriority] = useState<TaskPriority>("medium");
  const [newHours, setNewHours] = useState("4");
  const [selectedTask, setSelectedTask] = useState<Task | null>(null);
  const [depId, setDepId] = useState("");
  const [assignMemberId, setAssignMemberId] = useState("");
  const [taskSkillsInput, setTaskSkillsInput] = useState("");
  const [recommendations, setRecommendations] = useState<
    {
      id: string;
      membership_id: string;
      full_name: string;
      total_score: number;
      explanation: string;
      warnings: string[];
    }[]
  >([]);
  const [showAiModal, setShowAiModal] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const canManage =
    activeOrg?.role === "owner" ||
    activeOrg?.role === "admin" ||
    activeOrg?.role === "manager";

  const projectQuery = useQuery({
    queryKey: ["project", activeOrg?.id, projectId],
    enabled: Boolean(activeOrg && projectId),
    queryFn: () =>
      apiFetch<Project>(`/api/v1/orgs/${activeOrg!.id}/projects/${projectId!}`),
  });

  const tasksQuery = useQuery({
    queryKey: ["tasks", activeOrg?.id, projectId],
    enabled: Boolean(activeOrg && projectId),
    queryFn: () =>
      apiFetch<TaskListResponse>(
        `/api/v1/orgs/${activeOrg!.id}/projects/${projectId!}/tasks?limit=100`,
      ),
  });

  const membersQuery = useQuery({
    queryKey: ["org-members", activeOrg?.id],
    enabled: Boolean(activeOrg),
    queryFn: () =>
      apiFetch<OrgMember[]>(`/api/v1/orgs/${activeOrg!.id}/members`),
  });

  const activityQuery = useQuery({
    queryKey: ["activity", activeOrg?.id, projectId],
    enabled: Boolean(activeOrg && projectId && tab === "activity"),
    queryFn: () =>
      apiFetch<ActivityItem[]>(
        `/api/v1/orgs/${activeOrg!.id}/projects/${projectId!}/activity`,
      ),
  });

  function refreshAll() {
    void queryClient.invalidateQueries({
      queryKey: ["tasks", activeOrg?.id, projectId],
    });
    void queryClient.invalidateQueries({
      queryKey: ["activity", activeOrg?.id, projectId],
    });
  }

  const createTaskMutation = useMutation({
    mutationFn: () =>
      apiFetch<Task>(
        `/api/v1/orgs/${activeOrg!.id}/projects/${projectId!}/tasks`,
        {
          method: "POST",
          body: JSON.stringify({
            title: newTitle,
            priority: newPriority,
            estimated_hours: Number(newHours) || 4,
          }),
        },
      ),
    onSuccess: () => {
      setNewTitle("");
      setActionError(null);
      refreshAll();
    },
    onError: (err) => {
      setActionError(
        err instanceof ApiError ? err.message : "Failed to create task.",
      );
    },
  });

  const updateStatusMutation = useMutation({
    mutationFn: (vars: { taskId: string; status: TaskStatus }) =>
      apiFetch<Task>(`/api/v1/orgs/${activeOrg!.id}/tasks/${vars.taskId}`, {
        method: "PATCH",
        body: JSON.stringify({ status: vars.status }),
      }),
    onSuccess: (updated) => {
      setActionError(null);
      if (selectedTask?.id === updated.id) setSelectedTask(updated);
      refreshAll();
    },
    onError: (err) => {
      setActionError(
        err instanceof ApiError ? err.message : "Cannot update task status.",
      );
    },
  });

  const addDependencyMutation = useMutation({
    mutationFn: (vars: { taskId: string; predecessorId: string }) =>
      apiFetch<Task>(
        `/api/v1/orgs/${activeOrg!.id}/tasks/${vars.taskId}/dependencies`,
        {
          method: "POST",
          body: JSON.stringify({ predecessor_id: vars.predecessorId }),
        },
      ),
    onSuccess: (updated) => {
      setDepId("");
      setActionError(null);
      setSelectedTask(updated);
      refreshAll();
    },
    onError: (err) => {
      setActionError(
        err instanceof ApiError ? err.message : "Cannot add dependency.",
      );
    },
  });

  const assignMutation = useMutation({
    mutationFn: (vars: { taskId: string; membershipId: string }) =>
      apiFetch<Task>(
        `/api/v1/orgs/${activeOrg!.id}/tasks/${vars.taskId}/assignments`,
        {
          method: "POST",
          body: JSON.stringify({ membership_id: vars.membershipId }),
        },
      ),
    onSuccess: (updated) => {
      setAssignMemberId("");
      setActionError(null);
      setSelectedTask(updated);
      refreshAll();
    },
    onError: (err) => {
      setActionError(
        err instanceof ApiError ? err.message : "Cannot assign member.",
      );
    },
  });

  const saveTaskSkillsMutation = useMutation({
    mutationFn: (vars: { taskId: string; skills: string[] }) =>
      apiFetch(`/api/v1/orgs/${activeOrg!.id}/tasks/${vars.taskId}/skills`, {
        method: "PUT",
        body: JSON.stringify({ skills: vars.skills }),
      }),
    onSuccess: () => setActionError(null),
    onError: (err) =>
      setActionError(
        err instanceof ApiError ? err.message : "Cannot save skills.",
      ),
  });

  const recommendMutation = useMutation({
    mutationFn: (taskId: string) =>
      apiFetch<
        {
          id: string;
          membership_id: string;
          full_name: string;
          total_score: number;
          explanation: string;
          warnings: string[];
        }[]
      >(`/api/v1/orgs/${activeOrg!.id}/tasks/${taskId}/recommendations`, {
        method: "POST",
        body: JSON.stringify({}),
      }),
    onSuccess: (recs) => {
      setActionError(null);
      setRecommendations(recs);
    },
    onError: (err) =>
      setActionError(
        err instanceof ApiError
          ? err.message
          : "Cannot compute recommendations.",
      ),
  });

  const acceptRecMutation = useMutation({
    mutationFn: (recId: string) =>
      apiFetch<Task>(
        `/api/v1/orgs/${activeOrg!.id}/recommendations/${recId}/decide`,
        {
          method: "POST",
          body: JSON.stringify({ decision: "accepted" }),
        },
      ),
    onSuccess: (updated) => {
      setRecommendations([]);
      setActionError(null);
      setSelectedTask(updated);
      refreshAll();
    },
    onError: (err) =>
      setActionError(
        err instanceof ApiError ? err.message : "Cannot accept recommendation.",
      ),
  });

  function handleCreateTask(e: FormEvent) {
    e.preventDefault();
    if (!newTitle.trim()) return;
    createTaskMutation.mutate();
  }

  const tasks = tasksQuery.data?.items ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Link
            to="/projects"
            className="text-xs font-medium text-indigo-700 hover:underline"
          >
            ← All projects
          </Link>
          <h1 className="mt-1 text-2xl font-semibold text-slate-900">
            {projectQuery.data?.name ?? "Project"}
          </h1>
          {projectQuery.data?.description && (
            <p className="mt-1 text-sm text-slate-600">
              {projectQuery.data.description}
            </p>
          )}
        </div>

        <div className="flex items-center gap-2">
          <Link
            to={`/projects/${projectId!}/schedule`}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-800 hover:bg-slate-50"
          >
            Schedule Timeline
          </Link>
          {canManage && (
            <button
              onClick={() => setShowAiModal(true)}
              className="rounded-lg bg-indigo-700 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-800"
            >
              AI Breakdown
            </button>
          )}
          <div className="flex gap-2 rounded-lg border border-slate-200 bg-white p-1">
            <button
              onClick={() => setTab("board")}
              className={`rounded-md px-3 py-1.5 text-sm font-medium ${
                tab === "board"
                  ? "bg-indigo-50 text-indigo-700"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Kanban Board
            </button>
            <button
              onClick={() => setTab("activity")}
              className={`rounded-md px-3 py-1.5 text-sm font-medium ${
                tab === "activity"
                  ? "bg-indigo-50 text-indigo-700"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Activity Log
            </button>
          </div>
        </div>
      </div>

      {actionError && (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
        >
          {actionError}
        </div>
      )}

      {tab === "board" ? (
        <>
          {canManage && (
            <form
              onSubmit={handleCreateTask}
              className="flex flex-wrap gap-3 rounded-xl border border-slate-200 bg-white p-4"
            >
              <input
                type="text"
                required
                minLength={2}
                placeholder="New task title…"
                value={newTitle}
                onChange={(e) => setNewTitle(e.target.value)}
                className="flex-1 min-w-56 rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <select
                value={newPriority}
                onChange={(e) => setNewPriority(e.target.value as TaskPriority)}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="urgent">Urgent</option>
              </select>
              <input
                type="number"
                min="0.5"
                step="0.5"
                value={newHours}
                onChange={(e) => setNewHours(e.target.value)}
                aria-label="Estimated hours"
                className="w-24 rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <button
                type="submit"
                disabled={createTaskMutation.isPending}
                className="rounded-lg bg-indigo-700 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-800 disabled:opacity-50"
              >
                Add task
              </button>
            </form>
          )}

          {tasksQuery.isLoading ? (
            <p className="text-sm text-slate-500">Loading tasks…</p>
          ) : (
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
              {COLUMNS.map((col) => {
                const colTasks = tasks.filter((t) => t.status === col.key);
                return (
                  <section
                    key={col.key}
                    className="rounded-xl border border-slate-200 bg-slate-100/70 p-3 space-y-3 min-h-64"
                  >
                    <header className="flex items-center justify-between px-1">
                      <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                        {col.label}
                      </h2>
                      <span className="rounded-full bg-white px-2 py-0.5 text-xs font-medium text-slate-600">
                        {colTasks.length}
                      </span>
                    </header>

                    {colTasks.map((task) => (
                      <div
                        key={task.id}
                        className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-2xs space-y-2.5"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <button
                            onClick={() => {
                              setRecommendations([]);
                              setTaskSkillsInput("");
                              setSelectedTask(task);
                            }}
                            className="text-left text-sm font-medium text-slate-900 hover:text-indigo-700"
                          >
                            {task.title}
                          </button>
                          <span
                            className={`shrink-0 rounded px-1.5 py-0.5 text-[11px] font-medium capitalize ${PRIORITY_STYLES[task.priority]}`}
                          >
                            {task.priority}
                          </span>
                        </div>

                        <div className="flex items-center justify-between text-xs text-slate-500">
                          <span>{task.estimated_hours}h</span>
                          <span>
                            {task.assignees.length > 0
                              ? task.assignees
                                  .map((a) => a.full_name)
                                  .join(", ")
                              : "Unassigned"}
                          </span>
                        </div>

                        <select
                          aria-label={`Status for ${task.title}`}
                          value={task.status}
                          onChange={(e) =>
                            updateStatusMutation.mutate({
                              taskId: task.id,
                              status: e.target.value as TaskStatus,
                            })
                          }
                          className="w-full rounded border border-slate-200 bg-slate-50 px-2 py-1 text-xs text-slate-700"
                        >
                          {COLUMNS.map((opt) => (
                            <option key={opt.key} value={opt.key}>
                              {opt.label}
                            </option>
                          ))}
                        </select>
                      </div>
                    ))}
                  </section>
                );
              })}
            </div>
          )}
        </>
      ) : (
        <div className="rounded-xl border border-slate-200 bg-white divide-y divide-slate-200">
          {activityQuery.isLoading ? (
            <p className="p-6 text-sm text-slate-500">Loading activity…</p>
          ) : activityQuery.data?.length === 0 ? (
            <p className="p-6 text-sm text-slate-500">No activity yet.</p>
          ) : (
            activityQuery.data?.map((item) => (
              <div
                key={item.id}
                className="px-5 py-3.5 flex items-center justify-between text-sm"
              >
                <div>
                  <span className="font-medium text-slate-900">
                    {item.action}
                  </span>{" "}
                  <span className="text-slate-500">
                    ({JSON.stringify(item.details)})
                  </span>
                </div>
                <time className="text-xs text-slate-400">
                  {new Date(item.created_at).toLocaleString()}
                </time>
              </div>
            ))
          )}
        </div>
      )}

      {selectedTask && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <div className="w-full max-w-lg rounded-xl bg-white p-6 space-y-5 shadow-lg">
            <div className="flex items-start justify-between gap-4">
              <div>
                <h2 className="text-lg font-semibold text-slate-900">
                  {selectedTask.title}
                </h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  {selectedTask.estimated_hours}h · Priority:{" "}
                  {selectedTask.priority}
                </p>
              </div>
              <button
                onClick={() => setSelectedTask(null)}
                className="rounded-md border border-slate-200 px-2.5 py-1 text-xs text-slate-600 hover:bg-slate-50"
              >
                Close
              </button>
            </div>

            <div>
              <h3 className="text-xs font-semibold uppercase text-slate-500">
                Assignees
              </h3>
              <p className="mt-1 text-sm text-slate-700">
                {selectedTask.assignees.length > 0
                  ? selectedTask.assignees.map((a) => a.full_name).join(", ")
                  : "No assignees yet."}
              </p>
              {canManage && (
                <div className="mt-2 flex gap-2">
                  <select
                    value={assignMemberId}
                    onChange={(e) => setAssignMemberId(e.target.value)}
                    className="flex-1 rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
                  >
                    <option value="">Select member to assign…</option>
                    {membersQuery.data?.map((m) => (
                      <option key={m.membership_id} value={m.membership_id}>
                        {m.full_name} ({m.role})
                      </option>
                    ))}
                  </select>
                  <button
                    disabled={!assignMemberId || assignMutation.isPending}
                    onClick={() =>
                      assignMutation.mutate({
                        taskId: selectedTask.id,
                        membershipId: assignMemberId,
                      })
                    }
                    className="rounded-lg bg-indigo-700 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
                  >
                    Assign
                  </button>
                </div>
              )}
            </div>

            <div>
              <h3 className="text-xs font-semibold uppercase text-slate-500">
                Required Skills & Smart Allocation
              </h3>
              {canManage && (
                <div className="mt-2 space-y-2">
                  <div className="flex gap-2">
                    <input
                      placeholder="python, fastapi"
                      value={taskSkillsInput}
                      onChange={(e) => setTaskSkillsInput(e.target.value)}
                      className="flex-1 rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
                    />
                    <button
                      onClick={() =>
                        saveTaskSkillsMutation.mutate({
                          taskId: selectedTask.id,
                          skills: taskSkillsInput
                            .split(",")
                            .map((s) => s.trim())
                            .filter(Boolean),
                        })
                      }
                      className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium"
                    >
                      Save skills
                    </button>
                    <button
                      onClick={() => recommendMutation.mutate(selectedTask.id)}
                      disabled={recommendMutation.isPending}
                      className="rounded-lg bg-indigo-700 px-3 py-1.5 text-xs font-medium text-white"
                    >
                      {recommendMutation.isPending
                        ? "Scoring…"
                        : "Smart Allocate"}
                    </button>
                  </div>
                  {recommendations.length > 0 && (
                    <div className="space-y-2 pt-1">
                      {recommendations.map((rec) => (
                        <div
                          key={rec.id}
                          className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs space-y-1"
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-semibold text-slate-900">
                              {rec.full_name} · Score{" "}
                              {rec.total_score.toFixed(2)}
                            </span>
                            <button
                              onClick={() => acceptRecMutation.mutate(rec.id)}
                              className="rounded bg-emerald-700 px-2.5 py-1 text-white font-medium"
                            >
                              Accept
                            </button>
                          </div>
                          <p className="text-slate-600">{rec.explanation}</p>
                          {rec.warnings.length > 0 && (
                            <p className="text-amber-700">
                              ⚠ {rec.warnings.join(" ")}
                            </p>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            <div>
              <h3 className="text-xs font-semibold uppercase text-slate-500">
                Blocked by (Predecessors)
              </h3>
              <ul className="mt-1 space-y-1 text-sm text-slate-700">
                {selectedTask.predecessor_ids.length === 0 ? (
                  <li className="text-slate-500">None</li>
                ) : (
                  selectedTask.predecessor_ids.map((pid) => {
                    const pred = tasks.find((t) => t.id === pid);
                    return <li key={pid}>• {pred?.title ?? pid}</li>;
                  })
                )}
              </ul>
              {canManage && (
                <div className="mt-2 flex gap-2">
                  <select
                    value={depId}
                    onChange={(e) => setDepId(e.target.value)}
                    className="flex-1 rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
                  >
                    <option value="">Add predecessor task…</option>
                    {tasks
                      .filter((t) => t.id !== selectedTask.id)
                      .map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.title}
                        </option>
                      ))}
                  </select>
                  <button
                    disabled={!depId || addDependencyMutation.isPending}
                    onClick={() =>
                      addDependencyMutation.mutate({
                        taskId: selectedTask.id,
                        predecessorId: depId,
                      })
                    }
                    className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-50"
                  >
                    Add
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
      {showAiModal && activeOrg && projectId && (
        <AiDecomposeModal
          orgId={activeOrg.id}
          projectId={projectId}
          onClose={() => setShowAiModal(false)}
          onApproved={refreshAll}
        />
      )}
    </div>
  );
}
