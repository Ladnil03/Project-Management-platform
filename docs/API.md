# API guide

Public read-only endpoints accept no body or parameters. Every response includes X-Request-ID. OpenAPI is available at /openapi.json and /docs.

| Example request | Purpose | HTTP 200 example | Failure |
|---|---|---|---|
| GET /api/v1/health/live | Check API responsiveness | {"status":"alive"} | Connection failure if offline |
| GET /api/v1/health/ready | Execute a vector cast in PostgreSQL and ping Redis and check active row security within fifteen seconds | {"status":"ready"} | HTTP 503 on dependency failure |

Example failure response

```json
{"error":{"code":"NOT_READY","message":"A required service is unavailable.","details":{},"request_id":"7bdb0461-2290-4d93-b370-b67a7ad31ec4"}}
```

Readiness does not call Groq or check worker availability. Check the worker separately using Celery. Authenticated endpoints use Bearer access tokens. The refresh and logout POSTs require the CSRF cookie value in the X-CSRF-Token header. Request validation errors report field locations and types without echoing values. The generated OpenAPI specification lists the project, task, allocation, scheduling, analytics, GitHub and AI endpoints.

## Background work

These routes are relative to `/api/v1/orgs/{org_id}`. Scheduling clients must now handle HTTP 202 and read the job result. A successful submission confirms durable acceptance. It does not confirm successful execution.

| Method and path | Result |
| --- | --- |
| `POST /projects/{project_id}/ai/decompose` | 202 with draft job |
| `POST /projects/{project_id}/schedules/generate` | 202 with schedule job |
| `POST /projects/{project_id}/schedules/simulate` | 202 with preview job |
| `POST /simulations/{simulation_id}/apply` | 202 with schedule job |
| `GET /jobs/{job_id}` | Status, attempts, result payload or error message |
| `GET /events` | Authenticated server-sent refresh events for this organization |
| `GET /operations/metrics` | Owner and admin backlog metrics and rolling 24-hour totals |

Use the submission's `id` to fetch the job. On `completed`, use `result_payload.id` for the schedule or simulation ID. On `failed` or `cancelled`, stop waiting. The earlier AI status route remains available.

The global GitHub webhook endpoint acknowledges accepted events with a queued status. Processing continues on the integrations queue.
