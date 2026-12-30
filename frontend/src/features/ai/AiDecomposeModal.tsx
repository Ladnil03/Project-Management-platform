import { useEffect, useState, type FormEvent } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ApiError, apiFetch } from "../../lib/api";

export interface DraftTaskItem {
  temp_id: string;
  title: string;
  description: string;
  acceptance_criteria: string[];
  estimated_hours: number;
  required_skills: string[];
  priority: "low" | "medium" | "high" | "urgent";
  dependencies: string[];
  assumptions: string[];
  unresolved_questions: string[];
}

interface JobStatusResponse {
  id: string;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  error_message: string | null;
  result_payload: {
    tasks: DraftTaskItem[];
    summary_assumptions?: string[];
    summary_questions?: string[];
  } | null;
}

interface Props {
  orgId: string;
  projectId: string;
  onClose: () => void;
  onApproved: () => void;
}

export function AiDecomposeModal({
  orgId,
  projectId,
  onClose,
  onApproved,
}: Props) {
  const [requirement, setRequirement] = useState("");
  const [jobId, setJobId] = useState<string | null>(null);
  const [drafts, setDrafts] = useState<DraftTaskItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  const startMutation = useMutation({
    mutationFn: () =>
      apiFetch<JobStatusResponse>(
        `/api/v1/orgs/${orgId}/projects/${projectId}/ai/decompose`,
        {
          method: "POST",
          body: JSON.stringify({ requirement_text: requirement }),
        },
      ),
    onSuccess: (job) => {
      setError(null);
      setJobId(job.id);
    },
    onError: (err) => {
      setError(
        err instanceof ApiError ? err.message : "Failed to start AI job.",
      );
    },
  });

  const jobQuery = useQuery({
    queryKey: ["ai-job", orgId, jobId],
    enabled: Boolean(jobId),
    queryFn: () =>
      apiFetch<JobStatusResponse>(`/api/v1/orgs/${orgId}/ai/jobs/${jobId!}`),
    refetchInterval: (q) => {
      const status = q.state.data?.status;
      return status === "queued" || status === "running" ? 1500 : false;
    },
  });

  useEffect(() => {
    const tasks = jobQuery.data?.result_payload?.tasks;
    if (jobQuery.data?.status === "completed" && tasks && drafts.length === 0) {
      setDrafts(tasks);
    }
  }, [jobQuery.data, drafts.length]);

  const approveMutation = useMutation({
    mutationFn: () =>
      apiFetch(
        `/api/v1/orgs/${orgId}/projects/${projectId}/ai/jobs/${jobId!}/approve`,
        {
          method: "POST",
          body: JSON.stringify({ tasks: drafts }),
        },
      ),
    onSuccess: () => {
      onApproved();
      onClose();
    },
    onError: (err) => {
      setError(
        err instanceof ApiError ? err.message : "Failed to approve drafts.",
      );
    },
  });

  function handleGenerate(e: FormEvent) {
    e.preventDefault();
    if (requirement.trim().length < 10) {
      setError("Requirement must be at least 10 characters.");
      return;
    }
    setDrafts([]);
    startMutation.mutate();
  }

  function updateDraft(index: number, patch: Partial<DraftTaskItem>) {
    setDrafts((prev) =>
      prev.map((item, idx) => (idx === index ? { ...item, ...patch } : item)),
    );
  }

  const jobStatus = jobQuery.data?.status;
  const isPolling =
    Boolean(jobId) &&
    (jobStatus === undefined ||
      jobStatus === "queued" ||
      jobStatus === "running");

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
      <div className="w-full max-w-3xl max-h-[90vh] overflow-y-auto rounded-xl bg-white p-6 space-y-5 shadow-xl">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">
              AI Requirement Breakdown
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              AI suggests draft tasks. Nothing is saved until you review and
              approve.
            </p>
          </div>
          <button
            onClick={onClose}
            className="rounded-md border border-slate-200 px-2.5 py-1 text-xs text-slate-600 hover:bg-slate-50"
          >
            Close
          </button>
        </div>

        {error && (
          <div
            role="alert"
            className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
          >
            {error}
          </div>
        )}

        {!jobId && (
          <form onSubmit={handleGenerate} className="space-y-4">
            <div>
              <label
                htmlFor="ai-requirement"
                className="block text-sm font-medium text-slate-700"
              >
                Project requirement
              </label>
              <textarea
                id="ai-requirement"
                rows={5}
                required
                placeholder="Describe the feature, constraints, and acceptance expectations…"
                value={requirement}
                onChange={(e) => setRequirement(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg border border-slate-300 px-4 py-2 text-sm text-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={startMutation.isPending}
                className="rounded-lg bg-indigo-700 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-800 disabled:opacity-50"
              >
                {startMutation.isPending ? "Starting…" : "Generate draft tasks"}
              </button>
            </div>
          </form>
        )}

        {isPolling && (
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-6 text-center text-sm text-slate-600">
            Generating structured draft tasks… (status: {jobStatus ?? "queued"})
          </div>
        )}

        {jobStatus === "failed" && (
          <div className="rounded-lg border border-red-200 bg-red-50 p-4 space-y-3">
            <p className="text-sm text-red-800">
              {jobQuery.data?.error_message ??
                "AI decomposition failed. You can create tasks manually."}
            </p>
            <button
              onClick={onClose}
              className="rounded-lg border border-red-300 bg-white px-3 py-1.5 text-sm font-medium text-red-800"
            >
              Return to manual board
            </button>
          </div>
        )}

        {jobStatus === "completed" && drafts.length > 0 && (
          <div className="space-y-4">
            {(jobQuery.data?.result_payload?.summary_questions?.length ?? 0) >
              0 && (
              <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                <strong>Unresolved questions:</strong>{" "}
                {jobQuery.data?.result_payload?.summary_questions?.join(" · ")}
              </div>
            )}

            <div className="space-y-3">
              {drafts.map((item, idx) => (
                <div
                  key={item.temp_id}
                  className="rounded-lg border border-slate-200 p-4 space-y-3"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-mono text-slate-700">
                      {item.temp_id}
                    </span>
                    <button
                      type="button"
                      onClick={() =>
                        setDrafts((prev) => prev.filter((_, i) => i !== idx))
                      }
                      className="text-xs text-red-600 hover:underline"
                    >
                      Remove
                    </button>
                  </div>

                  <div className="grid gap-3 md:grid-cols-3">
                    <input
                      aria-label={`Title for ${item.temp_id}`}
                      value={item.title}
                      onChange={(e) =>
                        updateDraft(idx, { title: e.target.value })
                      }
                      className="md:col-span-2 rounded border border-slate-300 px-2.5 py-1.5 text-sm font-medium"
                    />
                    <div className="flex gap-2">
                      <select
                        value={item.priority}
                        onChange={(e) =>
                          updateDraft(idx, {
                            priority: e.target
                              .value as DraftTaskItem["priority"],
                          })
                        }
                        className="rounded border border-slate-300 px-2 py-1.5 text-xs"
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
                        value={item.estimated_hours}
                        onChange={(e) =>
                          updateDraft(idx, {
                            estimated_hours: Number(e.target.value) || 1,
                          })
                        }
                        className="w-20 rounded border border-slate-300 px-2 py-1.5 text-xs"
                      />
                    </div>
                  </div>

                  <p className="text-xs text-slate-600">{item.description}</p>
                  <div className="flex flex-wrap gap-3 text-xs text-slate-500">
                    <span>
                      Skills: {item.required_skills.join(", ") || "None"}
                    </span>
                    <span>
                      Depends on: {item.dependencies.join(", ") || "None"}
                    </span>
                  </div>
                </div>
              ))}
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg border border-slate-300 px-4 py-2 text-sm text-slate-700"
              >
                Discard drafts
              </button>
              <button
                type="button"
                disabled={approveMutation.isPending || drafts.length === 0}
                onClick={() => approveMutation.mutate()}
                className="rounded-lg bg-emerald-700 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-800 disabled:opacity-50"
              >
                {approveMutation.isPending
                  ? "Creating tasks…"
                  : `Approve & create ${drafts.length} tasks`}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
