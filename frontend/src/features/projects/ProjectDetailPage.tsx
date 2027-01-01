import {
  ArrowLeft,
  CalendarDays,
  Circle,
  CircleCheck,
  CircleDot,
  CircleDashed,
  Clock3,
  Columns3,
  History,
  ListTree,
  Plus,
  TriangleAlert,
  Users,
} from "lucide-react";
import { Panel } from "../../components/ui/Panel";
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
  entity_id: string;
  details: Record<string, unknown>;
  created_at: string;
}

const COLUMNS: { key: TaskStatus; label: string }[] = [
  { key: "todo", label: "To do" },
  { key: "in_progress", label: "In progress" },
  { key: "in_review", label: "In review" },
  { key: "done", label: "Done" },
];

const STATUS_ICONS = {
  todo: Circle,
  in_progress: CircleDot,
  in_review: CircleDashed,
  done: CircleCheck,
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
      setSelectedTask((current) =>
        current?.id === updated.id ? updated : current,
      );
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
      setSelectedTask((current) =>
        current?.id === updated.id ? updated : current,
      );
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
      setSelectedTask((current) =>
        current?.id === updated.id ? updated : current,
      );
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
    onSuccess: () => setActionError(null),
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
      recommendMutation.reset();
      setActionError(null);
      setSelectedTask((current) =>
        current?.id === updated.id ? updated : current,
      );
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
  const recommendations = recommendMutation.data ?? [];

  return (
    <div className="space-y-5">
      <header className="page-header">
        <div className="min-w-0 flex-1 basis-80">
          <Link to="/projects" className="back-link mb-2">
            <ArrowLeft size={15} /> All projects
          </Link>
          <h1>{projectQuery.data?.name ?? "Project"}</h1>
          {projectQuery.data?.description && (
            <p>{projectQuery.data.description}</p>
          )}
        </div>
        <div className="flex items-center flex-wrap gap-2">
          <Link
            to={`/projects/${projectId!}/schedule`}
            className="secondary max-sm:px-2.5"
          >
            <CalendarDays size={16} />
            Schedule timeline
          </Link>
          {canManage && (
            <button
              onClick={() => setShowAiModal(true)}
              className="secondary max-sm:px-2.5"
            >
              <ListTree size={16} />
              AI breakdown
            </button>
          )}
        </div>
      </header>
      <div className="flex gap-6 border-b border-line">
        {(["board", "activity"] as const).map((view) => (
          <button
            key={view}
            onClick={() => setTab(view)}
            aria-pressed={tab === view}
            className="py-3 flex gap-2 items-center font-medium text-muted border-b-2 border-transparent aria-pressed:text-ink aria-pressed:border-accent hover:text-ink"
          >
            {view === "board" ? (
              <>
                <Columns3 size={16} />
                Kanban board
              </>
            ) : (
              <>
                <History size={16} />
                Activity log
              </>
            )}
          </button>
        ))}
      </div>
      {projectQuery.isError && (
        <p role="alert" className="notice error">
          Could not open this project. Check your access or return to the
          project list.
        </p>
      )}
      {actionError && !selectedTask && (
        <p role="alert" className="notice error">
          {actionError}
        </p>
      )}
      {tab === "board" ? (
        <>
          {canManage && (
            <form
              onSubmit={handleCreateTask}
              className="grid grid-cols-[minmax(0,1fr)_5rem_auto] sm:grid-cols-[minmax(0,1fr)_8rem_6rem_auto] gap-2 sm:gap-3"
            >
              <input
                required
                minLength={2}
                aria-label="New task title"
                placeholder="New task title…"
                value={newTitle}
                onChange={(e) => setNewTitle(e.target.value)}
                className="max-sm:col-span-3"
              />
              <select
                value={newPriority}
                aria-label="Priority"
                onChange={(e) => setNewPriority(e.target.value as TaskPriority)}
              >
                {["low", "medium", "high", "urgent"].map((priority) => (
                  <option key={priority} value={priority}>
                    {priority[0].toUpperCase() + priority.slice(1)}
                  </option>
                ))}
              </select>
              <label className="relative">
                <input
                  type="number"
                  min="0.5"
                  step="0.5"
                  value={newHours}
                  onChange={(e) => setNewHours(e.target.value)}
                  aria-label="Estimated hours"
                  className="w-full pr-6 font-normal"
                />
                <span className="absolute top-1/2 -translate-y-1/2 right-2 text-muted pointer-events-none">
                  h
                </span>
              </label>
              <button
                type="submit"
                disabled={createTaskMutation.isPending}
                className="primary max-sm:px-3"
              >
                <Plus size={16} />
                Add task
              </button>
            </form>
          )}
          {tasksQuery.isLoading ? (
            <p role="status" className="text-muted">
              Loading tasks…
            </p>
          ) : tasksQuery.isError ? (
            <p role="alert" className="notice error">
              Could not load tasks.{" "}
              <button
                className="text-link"
                onClick={() => void tasksQuery.refetch()}
              >
                Try again
              </button>
            </p>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-x-4 gap-y-6 items-start">
              {COLUMNS.map(({ key, label }) => {
                const colTasks = tasks.filter((t) => t.status === key);
                const StatusIcon = STATUS_ICONS[key];
                return (
                  <section key={key} className="min-w-0 space-y-2.5">
                    <header className="flex items-center gap-2 py-1.5">
                      <StatusIcon
                        size={16}
                        className={
                          key === "in_progress" ? "text-accent" : "text-muted"
                        }
                      />
                      <h2 className="text-sm tracking-normal">{label}</h2>
                      <span className="text-muted text-[13px]">
                        {colTasks.length}
                      </span>
                    </header>
                    {!colTasks.length && (
                      <p className="rounded-lg bg-ice/70 py-5 text-center text-[13px] text-muted">
                        No tasks
                      </p>
                    )}
                    {colTasks.map((task) => {
                      return (
                        <article
                          key={task.id}
                          className="relative rounded-lg border border-line hover:border-accent focus-within:border-accent p-3.5 space-y-3"
                        >
                          <div className="flex items-center justify-between gap-2 text-xs text-muted">
                            <span
                              className={`flex items-center gap-1.5 capitalize font-medium ${task.priority === "urgent" ? "text-danger" : task.priority === "high" ? "text-ink font-semibold" : ""}`}
                            >
                              {task.priority === "urgent" && (
                                <TriangleAlert size={14} />
                              )}
                              {task.priority}
                            </span>
                            <span className="flex items-center gap-1">
                              <Clock3 size={13} />
                              {task.estimated_hours}h
                            </span>
                          </div>
                          <button
                            className="block text-left font-medium after:absolute after:inset-0 after:rounded-lg"
                            onClick={() => {
                              setTaskSkillsInput("");
                              setAssignMemberId("");
                              setDepId("");
                              setActionError(null);
                              recommendMutation.reset();
                              saveTaskSkillsMutation.reset();
                              setSelectedTask(task);
                            }}
                          >
                            {task.title}
                          </button>
                          <div className="flex gap-2 items-center justify-between">
                            <span className="text-xs text-muted">
                              {task.assignees
                                .map((a) => a.full_name)
                                .join(", ") || "Unassigned"}
                            </span>
                            <select
                              aria-label={`Status for ${task.title}`}
                              value={task.status}
                              disabled={
                                updateStatusMutation.isPending &&
                                updateStatusMutation.variables.taskId ===
                                  task.id
                              }
                              onChange={(e) =>
                                updateStatusMutation.mutate({
                                  taskId: task.id,
                                  status: e.target.value as TaskStatus,
                                })
                              }
                              className="relative z-10 min-h-8 max-sm:min-h-10 shrink-0 w-[104px] px-1.5 py-1 bg-ice border-transparent rounded-md text-xs font-medium"
                            >
                              {COLUMNS.map((opt) => (
                                <option key={opt.key} value={opt.key}>
                                  {opt.label}
                                </option>
                              ))}
                            </select>
                          </div>
                        </article>
                      );
                    })}
                  </section>
                );
              })}
            </div>
          )}
        </>
      ) : activityQuery.isLoading ? (
        <p className="text-muted">Loading activity…</p>
      ) : activityQuery.isError ? (
        <p role="alert" className="notice error">
          Could not load activity.
        </p>
      ) : !activityQuery.data?.length ? (
        <p className="text-muted">No activity yet.</p>
      ) : (
        <ol className="divide-y divide-line">
          {activityQuery.data.map((item) => {
            const task = tasks.find((t) => t.id === item.entity_id);
            const member = membersQuery.data?.find(
              (m) => m.membership_id === item.details.membership_id,
            );
            const subject =
              task?.title ?? item.details.title ?? item.details.name;
            const description = [
              subject,
              member?.full_name,
              item.details.status,
              item.details.version && `Version ${item.details.version}`,
            ]
              .filter(Boolean)
              .join(" · ");
            return (
              <li
                key={item.id}
                className="flex flex-col sm:flex-row sm:items-start gap-1 sm:gap-5 justify-between py-3.5"
              >
                <details className="min-w-0">
                  <summary className="cursor-pointer text-muted">
                    <span className="text-ink font-medium first-letter:uppercase inline-block">
                      {item.action.replace(/[._]/g, " ")}
                    </span>
                    {description && <span> · {description}</span>}
                  </summary>
                  <pre className="whitespace-pre-wrap [overflow-wrap:anywhere] text-muted text-xs p-3 mt-2 bg-ice rounded-md">
                    {JSON.stringify(item.details, null, 2)}
                  </pre>
                </details>
                <time
                  className="text-xs text-muted shrink-0 pt-0.5"
                  dateTime={item.created_at}
                >
                  {new Date(item.created_at).toLocaleString()}
                </time>
              </li>
            );
          })}
        </ol>
      )}
      {selectedTask && (
        <Panel
          title={selectedTask.title}
          side="right"
          onClose={() => setSelectedTask(null)}
          description={`${selectedTask.estimated_hours}h estimate · ${selectedTask.priority} priority`}
        >
          {selectedTask.description && (
            <p className="whitespace-pre-line">{selectedTask.description}</p>
          )}
          {actionError && (
            <p role="alert" className="notice error">
              {actionError}
            </p>
          )}
          <section className="space-y-3">
            <h3>Assignees</h3>
            <p className="text-muted">
              {selectedTask.assignees.map((a) => a.full_name).join(", ") ||
                "No assignees yet."}
            </p>
            {canManage && (
              <div className="flex gap-2">
                <select
                  className="flex-1"
                  aria-label="Member to assign"
                  value={assignMemberId}
                  onChange={(e) => setAssignMemberId(e.target.value)}
                >
                  <option value="">Select member…</option>
                  {membersQuery.data?.map((m) => (
                    <option key={m.membership_id} value={m.membership_id}>
                      {m.full_name} ({m.role})
                    </option>
                  ))}
                </select>
                <button
                  className="primary"
                  disabled={!assignMemberId || assignMutation.isPending}
                  onClick={() =>
                    assignMutation.mutate({
                      taskId: selectedTask.id,
                      membershipId: assignMemberId,
                    })
                  }
                >
                  Assign
                </button>
              </div>
            )}
          </section>
          {canManage && (
            <section className="section">
              <div>
                <h3>Required skills</h3>
                <p className="text-[13px] text-muted mt-1">
                  Separate skills with commas. Save before comparing candidates.
                </p>
              </div>
              <div className="flex gap-2">
                <input
                  aria-label="Required skills"
                  className="flex-1"
                  placeholder="Python, FastAPI"
                  value={taskSkillsInput}
                  onChange={(e) => {
                    setTaskSkillsInput(e.target.value);
                    recommendMutation.reset();
                    saveTaskSkillsMutation.reset();
                  }}
                />
                <button
                  className="secondary"
                  disabled={saveTaskSkillsMutation.isPending}
                  onClick={() =>
                    saveTaskSkillsMutation.mutate({
                      taskId: selectedTask.id,
                      skills: taskSkillsInput
                        .split(",")
                        .map((s) => s.trim())
                        .filter(Boolean),
                    })
                  }
                >
                  Save skills
                </button>
              </div>
              {saveTaskSkillsMutation.isSuccess && (
                <p role="status" className="text-success">
                  Skills saved.
                </p>
              )}
              <button
                className="secondary w-full"
                disabled={
                  recommendMutation.isPending ||
                  saveTaskSkillsMutation.isPending
                }
                onClick={() => recommendMutation.mutate(selectedTask.id)}
              >
                <Users size={16} />
                {recommendMutation.isPending
                  ? "Comparing candidates…"
                  : "Smart Allocate"}
              </button>
              {recommendMutation.isSuccess && !recommendations.length && (
                <p role="status" className="text-muted">
                  No eligible candidates for this task.
                </p>
              )}
              {recommendations.length > 0 && (
                <div className="divide-y divide-line">
                  {recommendations.map((rec) => (
                    <div key={rec.id} className="py-3 space-y-2 text-[13px]">
                      <div className="flex items-center justify-between gap-2">
                        <div>
                          <p className="font-semibold text-sm">
                            {rec.full_name}
                          </p>
                          <p className="text-muted">
                            Score {rec.total_score.toFixed(2)}
                          </p>
                        </div>
                        <button
                          className="primary"
                          disabled={acceptRecMutation.isPending}
                          onClick={() => acceptRecMutation.mutate(rec.id)}
                        >
                          Accept
                        </button>
                      </div>
                      <div aria-hidden="true" className="h-1 bg-ice rounded">
                        <div
                          className="h-full rounded bg-accent"
                          style={{ width: `${rec.total_score * 100}%` }}
                        />
                      </div>
                      <p className="text-muted">{rec.explanation}</p>
                      {rec.warnings.length > 0 && (
                        <p className="notice warning">
                          {rec.warnings.join(" ")}
                        </p>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </section>
          )}
          <section className="section">
            <h3>Blocked by</h3>
            <ul className="space-y-1 text-muted">
              {!selectedTask.predecessor_ids.length ? (
                <li>No dependencies</li>
              ) : (
                selectedTask.predecessor_ids.map((pid) => (
                  <li key={pid}>
                    {tasks.find((t) => t.id === pid)?.title ?? pid}
                  </li>
                ))
              )}
            </ul>
            {canManage && (
              <div className="flex gap-2">
                <select
                  className="flex-1"
                  aria-label="Predecessor task"
                  value={depId}
                  onChange={(e) => setDepId(e.target.value)}
                >
                  <option value="">Select predecessor…</option>
                  {tasks
                    .filter((t) => t.id !== selectedTask.id)
                    .map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.title}
                      </option>
                    ))}
                </select>
                <button
                  className="secondary"
                  disabled={!depId || addDependencyMutation.isPending}
                  onClick={() =>
                    addDependencyMutation.mutate({
                      taskId: selectedTask.id,
                      predecessorId: depId,
                    })
                  }
                >
                  Add
                </button>
              </div>
            )}
          </section>
        </Panel>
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
