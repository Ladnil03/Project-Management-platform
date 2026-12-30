# Health API

Public read-only endpoints accept no body or parameters. Every response includes X-Request-ID. OpenAPI is available at /openapi.json and /docs.

| Example request | Purpose | HTTP 200 example | Failure |
|---|---|---|---|
| GET /api/v1/health/live | Check API responsiveness | {"status":"alive"} | Connection failure if offline |
| GET /api/v1/health/ready | Execute a vector cast in PostgreSQL and ping Redis within three seconds | {"status":"ready"} | HTTP 503 on dependency failure |

Example failure response

```json
{"error":{"code":"NOT_READY","message":"A required service is unavailable.","details":{},"request_id":"7bdb0461-2290-4d93-b370-b67a7ad31ec4"}}
```

Worker availability is checked separately with Celery inspect ping in Compose.
