# Health API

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
