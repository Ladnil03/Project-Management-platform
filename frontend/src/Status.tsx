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
    <div className="page">
      <header className="page-header">
        <div>
          <h1>System status</h1>
          <p>
            Checks the API, PostgreSQL with pgvector, and Redis every 30
            seconds.
          </p>
        </div>
      </header>
      <div className="max-w-2xl flex flex-wrap gap-4 items-center justify-between border-y border-line py-5">
        <p role="status" className="flex items-center gap-3 font-medium">
          <span
            className={`size-2.5 rounded-full ${check.isFetching ? "bg-accent" : check.isError ? "bg-danger" : "bg-success"}`}
          />
          {check.isFetching
            ? "Checking services…"
            : check.isError
              ? "Readiness check failed"
              : "Services ready"}
        </p>
        <button
          className="secondary"
          disabled={check.isFetching}
          onClick={() => void check.refetch()}
        >
          Check again
        </button>
      </div>
    </div>
  );
}
