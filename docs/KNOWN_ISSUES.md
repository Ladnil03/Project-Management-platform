# Operational limits

- Skill scoring uses exact normalized names by default. For semantic scoring, provide a local 384-dimensional sentence transformer via `SKILL_MODEL_PATH`. Changing models requires a coordinated vector backfill.
- Scheduling uses UTC hourly slots and a single assignee per task. Generation and simulation reject projects over 500 tasks. Simulating unavailability without dates is preview-only.
- The latency metric covers recent requests on one API process. Use external telemetry for service-wide latency and capacity planning.
- GitHub installation onboarding requires the operator mapping in [setup](SETUP.md). Existing installations must be verified before enabling webhooks. Credential rotation and repository access changes need operational review.
- A readiness check verifies PostgreSQL, row security, pgvector and Redis. Verify actual Celery delivery, Groq responses and GitHub App events on staging before rollout. The offline tests use substitutes for those providers.
- Account registration has no email verification or password recovery flow. Restrict public signup at the deployment boundary until the desired identity policy is implemented.
