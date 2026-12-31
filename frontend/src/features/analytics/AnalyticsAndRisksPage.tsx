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

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">
          Analytics & Risk Alerts
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          System-level delivery metrics and deadline risks (no individual
          developer rankings).
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <p className="text-xs font-medium text-slate-500">
            Recommendation Acceptance
          </p>
          <p className="mt-2 text-2xl font-semibold text-slate-900">
            {a?.recommendation_acceptance_rate != null
              ? `${Math.round(a.recommendation_acceptance_rate * 100)}%`
              : "—"}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {a?.total_recommendation_decisions ?? 0} total decisions
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <p className="text-xs font-medium text-slate-500">
            Mean Estimate Error
          </p>
          <p className="mt-2 text-2xl font-semibold text-slate-900">
            {a?.mean_estimate_error_pct != null
              ? `${a.mean_estimate_error_pct}%`
              : "—"}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {a?.completed_tasks_with_actuals ?? 0} completed tasks
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <p className="text-xs font-medium text-slate-500">API P95 Latency</p>
          <p className="mt-2 text-2xl font-semibold text-slate-900">
            {a ? `${a.api_p95_latency_ms} ms` : "—"}
          </p>
          <p className="mt-1 text-xs text-slate-500">Rolling 1,000 requests</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <p className="text-xs font-medium text-slate-500">Open Risk Alerts</p>
          <p className="mt-2 text-2xl font-semibold text-slate-900">
            {a?.open_risk_alerts ?? 0}
          </p>
          <p className="mt-1 text-xs text-slate-500">Across organisation</p>
        </div>
      </div>

      {showOperations && (
        <section className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="font-medium text-slate-900">Background jobs</h2>
          {ops ? (
            <dl className="mt-4 grid grid-cols-2 gap-4 lg:grid-cols-5">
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
                <div key={label}>
                  <dt className="text-xs font-medium text-slate-500">
                    {label}
                  </dt>
                  <dd className="mt-1 text-xl font-semibold text-slate-900">
                    {value}
                  </dd>
                </div>
              ))}
            </dl>
          ) : (
            <p className="text-sm text-slate-500">
              {operations.isError
                ? "Job metrics unavailable."
                : "Loading job metrics…"}
            </p>
          )}
        </section>
      )}
      <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-medium text-slate-900">Project Risk Alerts</h2>
          <div className="flex items-center gap-2">
            <select
              value={activePid}
              onChange={(e) => setSelectedProjectId(e.target.value)}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
            >
              {projectsQ.data?.items.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
            {canManage && activePid && (
              <button
                onClick={() => evaluateMut.mutate()}
                disabled={evaluateMut.isPending}
                className="rounded-lg bg-indigo-700 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-800 disabled:opacity-50"
              >
                {evaluateMut.isPending ? "Scanning…" : "Scan risks"}
              </button>
            )}
          </div>
        </div>

        {risksQ.data?.length === 0 ? (
          <p className="text-sm text-slate-500">
            No risk alerts for this project.
          </p>
        ) : (
          <div className="divide-y divide-slate-200 text-sm">
            {risksQ.data?.map((r) => (
              <div
                key={r.id}
                className="py-3 flex items-center justify-between gap-4"
              >
                <div>
                  <span className="mr-2 rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-900 uppercase">
                    {r.severity}
                  </span>
                  <span className="text-slate-900">{r.message}</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-xs text-slate-500 capitalize">
                    {r.status}
                  </span>
                  {canManage && r.status === "open" && (
                    <button
                      onClick={() => ackMut.mutate(r.id)}
                      className="text-xs text-indigo-700 hover:underline"
                    >
                      Acknowledge
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
