// @vitest-environment jsdom
import { it, expect, vi, afterEach } from "vitest";
import { runPlanningJob } from "./jobs";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

it("returns the worker result without repeating the original POST", async () => {
  vi.useFakeTimers();
  const request = vi
    .fn()
    .mockResolvedValueOnce(Response.json({ id: "123" }, { status: 202 }))
    .mockResolvedValueOnce(Response.json({ status: "queued" }))
    .mockResolvedValueOnce(
      Response.json({ status: "completed", result_payload: { version: 2 } }),
    );
  vi.stubGlobal("fetch", request);
  const pending = runPlanningJob("team", "/api/v1/generate", {
    method: "POST",
  });
  await vi.advanceTimersByTimeAsync(5100);
  expect(await pending).toEqual({ version: 2 });
  expect(request.mock.calls.map(([url]) => url)).toEqual([
    "/api/v1/generate",
    "/api/v1/orgs/team/jobs/123",
    "/api/v1/orgs/team/jobs/123",
  ]);
});

it("surfaces a failed solve", async () => {
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValueOnce(Response.json({ id: "123" }))
      .mockResolvedValueOnce(
        Response.json({ status: "failed", error_message: "No capacity" }),
      ),
  );
  await expect(
    runPlanningJob("team", "/generate", { method: "POST" }),
  ).rejects.toThrow("No capacity");
});
