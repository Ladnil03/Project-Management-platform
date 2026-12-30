# Modular monolith

**Status** Accepted for Phase 0

**Context** A solo developer needs a small operating footprint and long-running work independent of HTTP.

**Decision** Share backend code and a database across API and Celery processes. Keep React in the same repository.

**Alternatives** Independent services permit independent rollout but require distributed contracts. Inline jobs tie request latency to solver and provider performance.

**Consequences** Simpler transactions and shared releases. Reconsider service extraction when scaling or failure isolation requires independent deployments.
