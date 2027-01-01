import { Panel } from "../../components/ui/Panel";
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
  const [loadedJobId, setLoadedJobId] = useState<string | null>(null);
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
      return status === "queued" || status === "running" ? 5000 : false;
    },
  });

  useEffect(() => {
    const tasks = jobQuery.data?.result_payload?.tasks;
    if (
      jobQuery.data?.status === "completed" &&
      tasks &&
      jobId !== loadedJobId
    ) {
      setDrafts(tasks);
      setLoadedJobId(jobId);
    }
  }, [jobQuery.data, jobId, loadedJobId]);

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
    !jobQuery.isError &&
    (jobStatus === undefined ||
      jobStatus === "queued" ||
      jobStatus === "running");

  return (
    <Panel
      title="AI requirement breakdown"
      description="Review and edit the draft before creating tasks on your board."
      onClose={onClose}
    >
      {error && (
        <div role="alert" className="notice error">
          {error}
        </div>
      )}

      {!jobId && (
        <form onSubmit={handleGenerate} className="space-y-4">
          <div>
            <label htmlFor="ai-requirement">Project requirement</label>
            <textarea
              id="ai-requirement"
              rows={5}
              required
              placeholder="Describe the feature, any constraints and how you’ll test it…"
              value={requirement}
              onChange={(e) => setRequirement(e.target.value)}
              className="mt-2 w-full"
            />
          </div>
          <div className="flex justify-end flex-wrap gap-2">
            <button type="button" onClick={onClose} className="secondary">
              Cancel
            </button>
            <button
              type="submit"
              disabled={startMutation.isPending}
              className="primary"
            >
              {startMutation.isPending ? "Starting…" : "Generate draft tasks"}
            </button>
          </div>
        </form>
      )}

      {isPolling && (
        <div
          role="status"
          className="rounded-lg bg-ice p-6 text-center text-muted"
        >
          {jobStatus === "running"
            ? "Generating draft tasks…"
            : "Waiting for the draft job to start…"}
        </div>
      )}

      {jobQuery.isError && (
        <p className="notice error" role="alert">
          Could not check the job.{" "}
          <button className="text-link" onClick={() => void jobQuery.refetch()}>
            Try again
          </button>
        </p>
      )}
      {(jobStatus === "failed" || jobStatus === "cancelled") && (
        <div className="notice error space-y-3">
          <p className="text-sm text-red-800">
            {jobQuery.data?.error_message ??
              "AI decomposition failed. You can create tasks manually."}
          </p>
          <button onClick={onClose} className="secondary">
            Return to manual board
          </button>{" "}
          <button className="quiet" onClick={() => setJobId(null)}>
            Edit requirement
          </button>
        </div>
      )}

      {jobStatus === "completed" &&
        loadedJobId === jobId &&
        drafts.length === 0 && (
          <p>
            No draft tasks left.{" "}
            <button className="text-link" onClick={() => setJobId(null)}>
              Edit requirement
            </button>
          </p>
        )}
      {jobStatus === "completed" && drafts.length > 0 && (
        <div className="space-y-4">
          {(jobQuery.data?.result_payload?.summary_questions?.length ?? 0) >
            0 && (
            <div className="notice warning">
              <strong>Unresolved questions:</strong>{" "}
              {jobQuery.data?.result_payload?.summary_questions?.join(" · ")}
            </div>
          )}

          <div className="space-y-3">
            {drafts.map((item, idx) => (
              <div
                key={item.temp_id}
                className="border-t border-line py-4 space-y-3"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="tag font-mono">{item.temp_id}</span>
                  <button
                    type="button"
                    onClick={() =>
                      setDrafts((prev) => prev.filter((_, i) => i !== idx))
                    }
                    className="text-[13px] py-1 text-danger hover:underline"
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
                    className="md:col-span-2 font-medium"
                  />
                  <div className="flex gap-2">
                    <select
                      value={item.priority}
                      onChange={(e) =>
                        updateDraft(idx, {
                          priority: e.target.value as DraftTaskItem["priority"],
                        })
                      }
                      aria-label={`Priority for ${item.temp_id}`}
                      className="flex-1 px-2"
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
                      aria-label={`Estimated hours for ${item.temp_id}`}
                      className="w-16 px-2"
                    />
                  </div>
                </div>

                <p className="text-sm text-muted">{item.description}</p>
                <div className="flex flex-wrap gap-3 text-[13px] text-muted">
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

          <div className="flex justify-end flex-wrap gap-2 pt-2">
            <button type="button" onClick={onClose} className="secondary">
              Discard drafts
            </button>
            <button
              type="button"
              disabled={approveMutation.isPending || drafts.length === 0}
              onClick={() => approveMutation.mutate()}
              className="primary"
            >
              {approveMutation.isPending
                ? "Creating tasks…"
                : `Approve & create ${drafts.length} task${drafts.length === 1 ? "" : "s"}`}
            </button>
          </div>
        </div>
      )}
    </Panel>
  );
}
