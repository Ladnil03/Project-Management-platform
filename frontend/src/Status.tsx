import { useQuery } from "@tanstack/react-query";

async function checkReady() {
  const response = await fetch("/api/v1/health/ready", {
    signal: AbortSignal.timeout(6000),
  });
  if (!response.ok || (await response.json()).status !== "ready")
    throw Error("Unavailable");
  return true;
}

export function Status() {
  const check = useQuery({
    queryKey: ["readiness"],
    queryFn: checkReady,
    retry: false,
    refetchInterval: 30000,
  });
  return (
    <main className="min-h-screen bg-slate-50 text-slate-950">
      <header className="flex gap-3 items-center bg-white border-b border-slate-200 py-5 px-6 font-semibold">
        <span
          aria-hidden="true"
          className="rounded-md bg-indigo-700 text-white px-2 py-1 text-sm"
        >
          PM
        </span>
        Project Management
      </header>
      <section className="mx-auto max-w-xl px-5 pt-20">
        <h1 className="text-3xl font-semibold tracking-tight">System status</h1>
        <p className="mt-2 text-sm text-slate-600">
          Checks the API, PostgreSQL with pgvector, and Redis every 30 seconds.
        </p>
        <div className="flex flex-wrap gap-4 items-center justify-between mt-7 rounded-xl border border-slate-200 bg-white p-5">
          <p role="status" className="flex items-center gap-3 font-medium">
            <span
              className={`size-3 rounded-full ${check.isFetching ? "bg-amber-500" : check.isError ? "bg-red-600" : "bg-emerald-600"}`}
            />
            {check.isFetching
              ? "Checking services…"
              : check.isError
                ? "Readiness check failed"
                : "Services ready"}
          </p>
          <button
            className="cursor-pointer rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium hover:bg-slate-50 disabled:opacity-50"
            disabled={check.isFetching}
            onClick={() => void check.refetch()}
          >
            Check again
          </button>
        </div>
      </section>
    </main>
  );
}
