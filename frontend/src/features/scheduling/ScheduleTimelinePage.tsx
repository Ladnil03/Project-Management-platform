import { ArrowLeft } from "lucide-react";
import { Avatar } from "../../components/Identity";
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

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <Link className="back-link mb-2" to={`/projects/${projectId!}`}>
            <ArrowLeft size={15} /> Back to Kanban board
          </Link>
          <h1>Schedule timeline</h1>
          {latest && (
            <div className="mt-2 flex items-center gap-2 text-[13px] text-muted flex-wrap">
              <span>Version {latest.version}</span>
              <span className="tag capitalize">{latest.status}</span>
              <span>CP-SAT · {latest.solver_status}</span>
            </div>
          )}
        </div>
        {canManage && (
          <div className="flex gap-2 flex-wrap">
            <button
              className={latest?.status === "draft" ? "secondary" : "primary"}
              onClick={() => generateMutation.mutate()}
              disabled={generateMutation.isPending}
            >
              {generateMutation.isPending
                ? "Solving…"
                : latest
                  ? "Replan schedule"
                  : "Generate schedule"}
            </button>
            {latest?.status === "draft" && (
              <button
                className="primary"
                disabled={approveMutation.isPending}
                onClick={() => approveMutation.mutate(latest.id)}
              >
                Approve v{latest.version}
              </button>
            )}
          </div>
        )}
      </header>
      {error && (
        <p role="alert" className="notice error">
          {error}
        </p>
      )}
      {schedulesQ.isLoading ? (
        <p className="text-muted" role="status">
          Loading schedules…
        </p>
      ) : schedulesQ.isError ? (
        <p role="alert" className="notice error">
          Could not load schedules.{" "}
          <button
            className="text-link"
            onClick={() => void schedulesQ.refetch()}
          >
            Try again
          </button>
        </p>
      ) : !latest ? (
        <div className="border-t border-line pt-6">
          <h2>No schedule yet</h2>
          <p className="mt-1 text-muted">
            {canManage
              ? "Assign tasks to team members, then generate a schedule."
              : "A manager can generate a schedule once tasks are assigned."}
          </p>
        </div>
      ) : (
        <div className="space-y-5">
          {latest.warnings.length > 0 && (
            <ul className="notice warning">
              {latest.warnings.map((warning, index) => (
                <li key={index}>{warning}</li>
              ))}
            </ul>
          )}
          {latest.entries.length ? (
            <Timeline entries={latest.entries} />
          ) : (
            <p className="text-muted">No tasks scheduled in this version.</p>
          )}
        </div>
      )}
      {canManage && (
        <section className="section">
          <div>
            <h2>What-if simulation</h2>
            <p className="text-muted mt-1">
              Preview the impact on deadlines before changing the schedule.
            </p>
          </div>
          <div className="form-strip">
            <label className="max-sm:w-full">
              Scenario
              <select
                value={simScenario}
                onChange={(e) =>
                  setSimScenario(e.target.value as typeof simScenario)
                }
              >
                <option value="new_urgent_task">New urgent task</option>
                <option value="unavailable_member">
                  My unavailability (preview only)
                </option>
              </select>
            </label>
            {simScenario === "new_urgent_task" && (
              <>
                <label className="flex-1 basis-48">
                  Task title
                  <input
                    value={simTitle}
                    onChange={(e) => setSimTitle(e.target.value)}
                  />
                </label>
                <label className="w-20">
                  Hours
                  <input
                    type="number"
                    min="1"
                    value={simHours}
                    onChange={(e) => setSimHours(e.target.value)}
                  />
                </label>
              </>
            )}
            <button
              className="secondary"
              onClick={() => simulateMutation.mutate()}
              disabled={simulateMutation.isPending}
            >
              {simulateMutation.isPending ? "Simulating…" : "Run simulation"}
            </button>
          </div>
          {simResult && (
            <div className="bg-ice rounded-lg p-4 flex items-center justify-between gap-4 flex-wrap">
              <div role="status" className="space-y-1">
                <h3>
                  Simulation ·{" "}
                  {simResult.scenario_type === "unavailable_member"
                    ? "My unavailability"
                    : "Urgent task"}
                </h3>
                <p>
                  Before · {simResult.before_summary.total_lateness_hours ?? 0}h
                  late ({simResult.before_summary.solver_status})
                </p>
                <p>
                  After · {simResult.after_summary.total_lateness_hours ?? 0}h
                  late ({simResult.after_summary.solver_status})
                </p>
              </div>
              {simResult.scenario_type !== "unavailable_member" && (
                <button
                  className="primary"
                  disabled={applySimMutation.isPending}
                  onClick={() => {
                    if (
                      window.confirm(
                        "Apply this simulation to the project schedule?",
                      )
                    )
                      applySimMutation.mutate(simResult.id);
                  }}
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

const tick = new Intl.DateTimeFormat(undefined, {
  month: "short",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});
const range = new Intl.DateTimeFormat(undefined, {
  year: "numeric",
  month: "short",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

function Timeline({ entries }: { entries: ScheduleEntry[] }) {
  const start = Math.min(...entries.map((entry) => Date.parse(entry.start_at)));
  const end = Math.max(...entries.map((entry) => Date.parse(entry.end_at)));
  const duration = Math.max(1, end - start);
  // Keep each person's entries together without changing the API's ordering of assignees.
  const byAssignee = new Map<string, ScheduleEntry[]>();
  for (const entry of entries) {
    const group = byAssignee.get(entry.membership_id) ?? [];
    group.push(entry);
    byAssignee.set(entry.membership_id, group);
  }
  return (
    <section
      aria-label="Scheduled tasks by assignee"
      className="border-t border-line divide-y divide-line"
    >
      <div className="timeline-row py-3 text-[13px] font-medium text-muted">
        <span className="max-md:hidden">Assignee</span>
        <span className="md:hidden">Tasks by assignee · local time</span>
        <span className="max-md:hidden">Task and local time</span>
        <span className="hidden md:flex justify-between gap-2 text-xs">
          <span>{tick.format(start)}</span>
          <span>{tick.format(end)}</span>
        </span>
      </div>
      {Array.from(byAssignee.values())
        .flat()
        .map((entry) => {
          const from = Date.parse(entry.start_at),
            to = Date.parse(entry.end_at);
          const times = range.formatRange(from, to);
          return (
            <div className="timeline-row py-3.5" key={entry.id}>
              <span className="inline-flex items-center gap-2.5 text-[13px]">
                <Avatar name={entry.assignee_name} />
                {entry.assignee_name}
              </span>
              <div className="space-y-1 max-md:pl-[42px]">
                <p className="font-medium">{entry.task_title}</p>
                <p className="text-[13px] text-muted">{times}</p>
                {entry.lateness_hours > 0 && (
                  <p className="text-xs text-danger font-medium">
                    {entry.lateness_hours}h late
                  </p>
                )}
              </div>
              <div
                className="hidden md:block relative h-5 rounded bg-ice"
                aria-hidden="true"
                title={times}
              >
                <span
                  className="absolute h-full min-w-px rounded bg-accent"
                  style={{
                    left: `${((from - start) / duration) * 100}%`,
                    width: `${((to - from) / duration) * 100}%`,
                  }}
                />
              </div>
            </div>
          );
        })}
    </section>
  );
}
