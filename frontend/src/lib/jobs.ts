import { useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { ApiError, apiFetch } from "./api";

interface Job<T> {
  id: string;
  status: string;
  result_payload: T | null;
  error_message: string | null;
}

const updates = new EventTarget();

export function useWorkspaceEvents(orgId?: string) {
  const client = useQueryClient();
  useEffect(() => {
    if (!orgId) return;
    const channel = orgId;
    const abort = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function connect() {
      try {
        const response = await apiFetch<Response>(
          `/api/v1/orgs/${orgId}/events`,
          {
            headers: { Accept: "text/event-stream" },
            signal: abort.signal,
          },
        );
        const stream = response.body
          ?.pipeThrough(new TextDecoderStream())
          .getReader();
        if (!stream) return;
        let buffer = "";
        while (!abort.signal.aborted) {
          const chunk = await stream.read();
          if (chunk.done) break;
          buffer += chunk.value;
          const frames = buffer.split("\n\n");
          buffer = frames.pop() ?? "";
          if (frames.some((frame) => frame.startsWith("data:"))) {
            updates.dispatchEvent(new Event(channel));
            void client.invalidateQueries({
              predicate: (q) => q.queryKey.includes(orgId),
            });
          }
        }
      } catch (error) {
        if (error instanceof ApiError && [401, 403].includes(error.status))
          return;
      }
      if (!abort.signal.aborted) timer = setTimeout(connect, 3000);
    }
    void connect();
    return () => {
      abort.abort();
      clearTimeout(timer);
    };
  }, [client, orgId]);
}

export async function runPlanningJob<T>(
  orgId: string,
  path: string,
  options: RequestInit,
): Promise<T> {
  const job = await apiFetch<Job<T>>(path, options);
  const deadline = Date.now() + 10 * 60 * 1000;
  while (Date.now() < deadline) {
    const current = await apiFetch<Job<T>>(
      `/api/v1/orgs/${orgId}/jobs/${job.id}`,
    );
    if (current.status === "completed" && current.result_payload)
      return current.result_payload;
    if (["failed", "cancelled"].includes(current.status))
      throw new ApiError(
        422,
        "JOB_FAILED",
        current.error_message ?? "Planning failed.",
      );
    await new Promise<void>((resolve) => {
      function wake() {
        clearTimeout(timer);
        updates.removeEventListener(orgId, wake);
        resolve();
      }
      const timer = setTimeout(wake, 5000);
      updates.addEventListener(orgId, wake);
    });
  }
  throw new ApiError(
    504,
    "JOB_PENDING",
    `Job ${job.id} is still pending. Check the worker before retrying.`,
  );
}
