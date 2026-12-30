# Database privileges and migrations

**Status** Accepted for local development

**Context** A runtime table owner could bypass tenant policies.

**Decision** Bootstrap a restricted login on the first database start. Run Alembic separately with the local bootstrap account for extension creation. Use the restricted login in API and worker. Add tenant tables together with their policies in later migrations.

**Alternatives** One privileged login is simpler but undermines isolation. Creating all domain tables now would freeze unresolved decisions.

**Consequences** Startup depends on successful migrations. Changing environment values cannot rotate existing database credentials. Production needs separate extension provisioning and a limited migration owner before deployment.
