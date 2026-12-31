import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { runPlanningJob } from "../../lib/jobs";
import { ApiError, apiFetch } from "../../lib/api";
import { useAuth } from "../auth/AuthContext";

interface ScheduleEntry {
  id: string;
  task_id: string;
  task_title: string;
  membership_id: string;
  assignee_name: string;
  start_at: string;
  end_at: string;
  lateness_hours: number;
}

interface Schedule {
  id: string;
  version: number;
  status: "draft" | "approved" | "superseded";
  solver_status: string;
  objective_value: number;
  warnings: string[];
  created_at: string;
  approved_at: string | null;
  entries: ScheduleEntry[];
}

export function ScheduleTimelinePage() {
  const { projectId } = useParams<{ projectId: string }>();
  const { activeOrg } = useAuth();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [simScenario, setSimScenario] = useState<
    | "extra_leave"
    | "new_urgent_task"
    | "unavailable_member"
    | "estimate_override"
  >("new_urgent_task");
  const [simResult, setSimResult] = useState<{
    id: string;
    scenario_type: string;
    before_summary: { total_lateness_hours?: number; solver_status?: string };
    after_summary: { total_lateness_hours?: number; solver_status?: string };
  } | null>(null);
  const [simTitle, setSimTitle] = useState("Urgent Security Patch");
  const [simHours, setSimHours] = useState("4");

  const canManage =
    activeOrg?.role === "owner" ||
    activeOrg?.role === "admin" ||
    activeOrg?.role === "manager";

  const schedulesQ = useQuery({
    queryKey: ["schedules", activeOrg?.id, projectId],
    enabled: Boolean(activeOrg && projectId),
    queryFn: () =>
      apiFetch<Schedule[]>(
        `/api/v1/orgs/${activeOrg!.id}/projects/${projectId!}/schedules`,
      ),
  });

  const generateMutation = useMutation({
    mutationFn: () =>
      runPlanningJob<Schedule>(
        activeOrg!.id,
        `/api/v1/orgs/${activeOrg!.id}/projects/${projectId!}/schedules/generate`,
        {
          method: "POST",
          body: JSON.stringify({}),
        },
      ),
    onSuccess: () => {
      setError(null);
      void qc.invalidateQueries({
        queryKey: ["schedules", activeOrg?.id, projectId],
      });
    },
    onError: (err) =>
      setError(
        err instanceof ApiError ? err.message : "Failed to generate schedule.",
      ),
  });

  const approveMutation = useMutation({
    mutationFn: (scheduleId: string) =>
      apiFetch<Schedule>(
        `/api/v1/orgs/${activeOrg!.id}/schedules/${scheduleId}/approve`,
        { method: "POST" },
      ),
    onSuccess: () => {
      setError(null);
      void qc.invalidateQueries({
        queryKey: ["schedules", activeOrg?.id, projectId],
      });
    },
    onError: (err) =>
      setError(
        err instanceof ApiError ? err.message : "Failed to approve schedule.",
      ),
  });

  const simulateMutation = useMutation({
    mutationFn: () =>
      runPlanningJob<{
        id: string;
        scenario_type: string;
        before_summary: {
          total_lateness_hours?: number;
          solver_status?: string;
        };
        after_summary: {
          total_lateness_hours?: number;
          solver_status?: string;
        };
      }>(
        activeOrg!.id,
        `/api/v1/orgs/${activeOrg!.id}/projects/${projectId!}/schedules/simulate`,
        {
          method: "POST",
          body: JSON.stringify({
            scenario_type: simScenario,
            membership_id: activeOrg?.membership_id,
            new_task_title: simTitle,
            new_task_hours: Number(simHours) || 4,
          }),
        },
      ),
    onSuccess: (res) => {
      setError(null);
      setSimResult(res);
    },
    onError: (err) =>
      setError(err instanceof ApiError ? err.message : "Simulation failed."),
  });

  const applySimMutation = useMutation({
    mutationFn: (simId: string) =>
      runPlanningJob<Schedule>(
        activeOrg!.id,
        `/api/v1/orgs/${activeOrg!.id}/simulations/${simId}/apply`,
        {
          method: "POST",
        },
      ),
    onError: (err) =>
      setError(
        err instanceof ApiError ? err.message : "Could not apply simulation.",
      ),
    onSuccess: () => {
      setError(null);
      setSimResult(null);
      void qc.invalidateQueries({
        queryKey: ["schedules", activeOrg?.id, projectId],
      });
    },
  });

  const latest = schedulesQ.data?.[0];

  const byAssignee = new Map<string, ScheduleEntry[]>();
  for (const e of latest?.entries ?? []) {
    const list = byAssignee.get(e.assignee_name) ?? [];
    list.push(e);
    byAssignee.set(e.assignee_name, list);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Link
            to={`/projects/${projectId!}`}
            className="text-xs font-medium text-indigo-700 hover:underline"
          >
            ← Back to Kanban board
          </Link>
          <h1 className="mt-1 text-2xl font-semibold text-slate-900">
            Schedule Timeline (CP-SAT)
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Constraint-based schedule respecting dependencies, working hours,
            leaves, and pinned tasks.
          </p>
        </div>

        {canManage && (
          <div className="flex gap-2">
            <button
              onClick={() => generateMutation.mutate()}
              disabled={generateMutation.isPending}
              className="rounded-lg bg-indigo-700 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-800 disabled:opacity-50"
            >
              {generateMutation.isPending
                ? "Solving…"
                : latest
                  ? "Replan schedule"
                  : "Generate schedule"}
            </button>
            {latest && latest.status === "draft" && (
              <button
                onClick={() => approveMutation.mutate(latest.id)}
                disabled={approveMutation.isPending}
                className="rounded-lg bg-emerald-700 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-800 disabled:opacity-50"
              >
                Approve v{latest.version}
              </button>
            )}
          </div>
        )}
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
        >
          {error}
        </div>
      )}

      {schedulesQ.isLoading ? (
        <p className="text-sm text-slate-500">Loading schedules…</p>
      ) : !latest ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-500">
          No schedule generated yet. Assign tasks to developers and click{" "}
          <strong>Generate schedule</strong>.
        </div>
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white p-4 text-sm">
            <span className="font-semibold">Version {latest.version}</span>
            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium capitalize">
              {latest.status}
            </span>
            <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-medium text-indigo-700">
              Solver: {latest.solver_status}
            </span>
          </div>

          {latest.warnings.length > 0 && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
              {latest.warnings.join(" · ")}
            </div>
          )}

          <div className="space-y-3">
            {Array.from(byAssignee.entries()).map(([name, entries]) => (
              <div
                key={name}
                className="rounded-xl border border-slate-200 bg-white p-4 space-y-2.5"
              >
                <h2 className="text-sm font-semibold text-slate-900">{name}</h2>
                <div className="grid gap-2 md:grid-cols-2 lg:grid-cols-3">
                  {entries.map((entry) => (
                    <div
                      key={entry.id}
                      className="rounded-lg border border-indigo-200 bg-indigo-50/50 p-3 text-xs space-y-1"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium text-slate-900">
                          {entry.task_title}
                        </span>
                        {entry.lateness_hours > 0 && (
                          <span className="rounded bg-red-100 px-1.5 py-0.5 text-[11px] font-medium text-red-700">
                            +{entry.lateness_hours}h late
                          </span>
                        )}
                      </div>
                      <p className="text-slate-600">
                        {new Date(entry.start_at).toLocaleString()} →{" "}
                        {new Date(entry.end_at).toLocaleString()}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {canManage && (
        <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
          <h2 className="font-medium text-slate-900">
            What-If Simulation (Isolated from Active Schedule)
          </h2>
          <div className="flex flex-wrap gap-3">
            <select
              value={simScenario}
              onChange={(e) =>
                setSimScenario(
                  e.target.value as
                    | "extra_leave"
                    | "new_urgent_task"
                    | "unavailable_member"
                    | "estimate_override",
                )
              }
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="new_urgent_task">New urgent task arrives</option>
              <option value="unavailable_member">
                My unavailability (preview only)
              </option>
            </select>
            {simScenario === "new_urgent_task" && (
              <>
                <input
                  value={simTitle}
                  onChange={(e) => setSimTitle(e.target.value)}
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
                <input
                  type="number"
                  min="1"
                  value={simHours}
                  onChange={(e) => setSimHours(e.target.value)}
                  className="w-20 rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </>
            )}
            <button
              onClick={() => simulateMutation.mutate()}
              disabled={simulateMutation.isPending}
              className="rounded-lg border border-indigo-700 px-4 py-2 text-sm font-medium text-indigo-700 hover:bg-indigo-50"
            >
              {simulateMutation.isPending ? "Simulating…" : "Run simulation"}
            </button>
          </div>
          {simResult && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm flex flex-wrap items-center justify-between gap-4">
              <div>
                <p>
                  <strong>Before:</strong>{" "}
                  {simResult.before_summary.total_lateness_hours ?? 0}h lateness
                  ({simResult.before_summary.solver_status})
                </p>
                <p>
                  <strong>After:</strong>{" "}
                  {simResult.after_summary.total_lateness_hours ?? 0}h lateness
                  ({simResult.after_summary.solver_status})
                </p>
              </div>
              {simResult.scenario_type !== "unavailable_member" && (
                <button
                  disabled={applySimMutation.isPending}
                  onClick={() => applySimMutation.mutate(simResult.id)}
                  className="rounded-lg bg-emerald-700 px-4 py-2 text-xs font-medium text-white"
                >
                  Apply simulation
                </button>
              )}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
