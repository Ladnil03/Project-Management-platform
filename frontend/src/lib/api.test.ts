// @vitest-environment jsdom
import { afterEach, expect, it, vi } from "vitest";
import { apiFetch, refreshSession, setAccessToken } from "./api";

afterEach(() => {
  setAccessToken(null);
  document.cookie = "csrf_token=; Max-Age=0; Path=/";
  vi.unstubAllGlobals();
});

it("shares refresh across simultaneous unauthorized responses", async () => {
  document.cookie = "csrf_token=mock; Path=/";
  setAccessToken("expired");
  let rotations = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, opts: RequestInit) => {
      if (path.endsWith("/refresh")) {
        rotations++;
        return Response.json({ access_token: "new" });
      }
      return new Headers(opts.headers).get("Authorization") === "Bearer new"
        ? Response.json({ ok: true })
        : new Response(null, { status: 401 });
    }),
  );
  const results = await Promise.all([
    apiFetch("/api/v1/a"),
    apiFetch("/api/v1/b"),
  ]);
  expect(rotations).toBe(1);
  expect(results).toEqual([{ ok: true }, { ok: true }]);
});

it("ignores a late refresh after logout", async () => {
  document.cookie = "csrf_token=mock; Path=/";
  const fetchMock = vi
    .fn()
    .mockResolvedValue(Response.json({ access_token: "stale" }));
  vi.stubGlobal("fetch", fetchMock);
  const loading = refreshSession();
  expect(refreshSession()).toBe(loading);
  setAccessToken(null);
  expect(await loading).toBeNull();
  fetchMock.mockResolvedValue(Response.json({ ok: true }));
  await apiFetch("/api/v1/a");
  expect(fetchMock.mock.lastCall?.[1].headers.has("Authorization")).toBe(false);
});
