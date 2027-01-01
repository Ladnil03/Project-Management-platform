import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../../lib/api";
import { useAuth } from "../auth/AuthContext";

interface OrgAnalytics {
  recommendation_acceptance_rate: number | null;
  total_recommendation_decisions: number;
  mean_estimate_error_pct: number | null;
  completed_tasks_with_actuals: number;
  api_p95_latency_ms: number;
  open_risk_alerts: number;
}

interface ProjectOption {
  id: string;
  name: string;
}

interface RiskAlert {
  id: string;
  severity: "medium" | "high" | "critical";
  message: string;
  status: "open" | "acknowledged";
  created_at: string;
}

export function AnalyticsAndRisksPage() {
  const { activeOrg } = useAuth();
  const qc = useQueryClient();
  const [selectedProjectId, setSelectedProjectId] = useState<string>("");

  const canManage =
    activeOrg?.role === "owner" ||
    activeOrg?.role === "admin" ||
    activeOrg?.role === "manager";

  const analyticsQ = useQuery({
    queryKey: ["org-analytics", activeOrg?.id],
    enabled: Boolean(activeOrg),
    queryFn: () =>
      apiFetch<OrgAnalytics>(`/api/v1/orgs/${activeOrg!.id}/analytics`),
  });

  const showOperations =
    activeOrg?.role === "owner" || activeOrg?.role === "admin";
  const operations = useQuery({
    queryKey: ["operations", activeOrg?.id],
    enabled: showOperations,
    refetchInterval: 30000,
    queryFn: () =>
      apiFetch<{
        jobs_24h: { kind: string; status: string; count: number }[];
        tokens_24h: number;
        pending: number;
        redelivered_pending: number;
        oldest_seconds: number;
      }>(`/api/v1/orgs/${activeOrg!.id}/operations/metrics`),
  });
  const ops = operations.data;
  const failures = ops?.jobs_24h
    .filter((row) => row.status === "failed")
    .reduce((n, row) => n + row.count, 0);

  const projectsQ = useQuery({
    queryKey: ["projects", activeOrg?.id],
    enabled: Boolean(activeOrg),
    queryFn: () =>
      apiFetch<{ items: ProjectOption[] }>(
        `/api/v1/orgs/${activeOrg!.id}/projects`,
      ),
  });

  const activePid = selectedProjectId || projectsQ.data?.items[0]?.id || "";

  const risksQ = useQuery({
    queryKey: ["risks", activeOrg?.id, activePid],
    enabled: Boolean(activeOrg && activePid),
    queryFn: () =>
      apiFetch<RiskAlert[]>(
        `/api/v1/orgs/${activeOrg!.id}/projects/${activePid}/risks`,
      ),
  });

  const evaluateMut = useMutation({
    mutationFn: () =>
      apiFetch<RiskAlert[]>(
        `/api/v1/orgs/${activeOrg!.id}/projects/${activePid}/risks/evaluate`,
        { method: "POST" },
      ),
    onSuccess: () => {
      void qc.invalidateQueries({
        queryKey: ["risks", activeOrg?.id, activePid],
      });
      void qc.invalidateQueries({ queryKey: ["org-analytics", activeOrg?.id] });
    },
  });

  const ackMut = useMutation({
    mutationFn: (riskId: string) =>
      apiFetch(`/api/v1/orgs/${activeOrg!.id}/risks/${riskId}/acknowledge`, {
        method: "PATCH",
      }),
    onSuccess: () => {
      void qc.invalidateQueries({
        queryKey: ["risks", activeOrg?.id, activePid],
      });
      void qc.invalidateQueries({ queryKey: ["org-analytics", activeOrg?.id] });
    },
  });

  const a = analyticsQ.data;

  const metrics = [
    ["Open risks", a?.open_risk_alerts, "All projects"],
    [
      "Acceptance rate",
      a?.recommendation_acceptance_rate != null
        ? `${Math.round(a.recommendation_acceptance_rate * 100)}%`
        : null,
      a ? `${a.total_recommendation_decisions} assignment decisions` : "",
    ],
    [
      "Mean estimate error",
      a?.mean_estimate_error_pct != null
        ? `${a.mean_estimate_error_pct}%`
        : null,
      a ? `${a.completed_tasks_with_actuals} completed tasks` : "",
    ],
    [
      "API latency (p95)",
      a ? `${a.api_p95_latency_ms} ms` : null,
      "Last 1,000 requests",
    ],
  ];
  return (
    <div className="page">
      <header className="page-header">
        <div>
          <h1>Analytics & risks</h1>
          <p>{activeOrg?.name}</p>
        </div>
      </header>
      {analyticsQ.isError ? (
        <p role="alert" className="notice error">
          Organisation metrics unavailable.{" "}
          <button
            className="text-link"
            onClick={() => void analyticsQ.refetch()}
          >
            Try again
          </button>
        </p>
      ) : (
        <dl
          aria-label="Organisation metrics"
          className="grid grid-cols-2 md:grid-cols-4 border-y border-line py-5 gap-y-5"
        >
          {metrics.map(([label, value, detail]) => (
            <div
              key={label}
              className="px-3 sm:px-4 xl:px-6 border-line md:border-l first:border-0 max-md:even:border-l first:pl-0 max-md:odd:pl-0"
            >
              <dt className="data-label">{label}</dt>
              <dd className="font-semibold text-[26px] tracking-tight my-1">
                {value ?? "—"}
              </dd>
              <dd className="text-xs text-muted">{detail}</dd>
            </div>
          ))}
        </dl>
      )}
      <section className="space-y-4">
        <div className="flex items-center justify-between gap-3 flex-wrap">
          <h2>Project risk alerts</h2>
          {activePid && (
            <div className="flex gap-2 min-w-0 max-sm:w-full">
              <select
                aria-label="Project"
                className="max-w-72 max-sm:flex-1"
                value={activePid}
                onChange={(e) => setSelectedProjectId(e.target.value)}
              >
                {projectsQ.data?.items.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
              {canManage && (
                <button
                  className="primary"
                  disabled={evaluateMut.isPending}
                  onClick={() => evaluateMut.mutate()}
                >
                  {evaluateMut.isPending ? "Scanning…" : "Scan risks"}
                </button>
              )}
            </div>
          )}
        </div>
        {(evaluateMut.isError || ackMut.isError) && (
          <p role="alert" className="notice error">
            Unable to update risks. Please try again.
          </p>
        )}
        {projectsQ.isError || risksQ.isError ? (
          <p role="alert" className="notice error">
            Could not load project risks.
          </p>
        ) : projectsQ.isLoading || risksQ.isLoading ? (
          <p role="status" className="text-muted">
            Loading risks…
          </p>
        ) : !activePid ? (
          <p className="text-muted">No projects to review yet.</p>
        ) : !risksQ.data?.length ? (
          <p role="status" className="text-muted">
            No risk alerts for this project.
          </p>
        ) : (
          <ul className="divide-y divide-line">
            {risksQ.data.map((r) => (
              <li
                key={r.id}
                className="py-3 flex items-center justify-between gap-3 flex-wrap"
              >
                <div className="flex items-start gap-3 basis-80 grow">
                  <span
                    className={`shrink-0 px-2 py-1 text-xs font-medium capitalize rounded-md ${r.severity === "critical" ? "text-danger bg-red-50" : "text-warning bg-amber-50"}`}
                  >
                    {r.severity}
                  </span>
                  <p className="pt-0.5">{r.message}</p>
                </div>
                <div className="flex items-center gap-4">
                  <span className="text-[13px] text-muted capitalize">
                    {r.status}
                  </span>
                  {canManage && r.status === "open" && (
                    <button
                      className="text-link py-2"
                      disabled={ackMut.isPending}
                      onClick={() => ackMut.mutate(r.id)}
                    >
                      Acknowledge
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
      {showOperations && (
        <section className="section">
          <h2>Background jobs</h2>
          {ops ? (
            <dl className="grid gap-4 grid-cols-2 md:grid-cols-5">
              {[
                ["Pending", ops.pending],
                [
                  "Oldest pending",
                  ops.pending ? Math.round(ops.oldest_seconds) + " s" : "—",
                ],
                ["Retried and pending", ops.redelivered_pending],
                ["Failed in 24h", failures],
                ["AI tokens in 24h", ops.tokens_24h.toLocaleString()],
              ].map(([label, value]) => (
                <div
                  key={label}
                  className="flex flex-col justify-between gap-1"
                >
                  <dt className="text-[13px] text-muted">{label}</dt>
                  <dd className="text-lg font-medium">{value}</dd>
                </div>
              ))}
            </dl>
          ) : (
            <p className="text-muted">
              {operations.isError
                ? "Job metrics unavailable."
                : "Loading job metrics…"}
            </p>
          )}
        </section>
      )}
    </div>
  );
}
