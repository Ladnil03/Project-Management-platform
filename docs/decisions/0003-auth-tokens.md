# Authentication and Refresh Token Rotation

**Status:** Accepted for Phase 1

**Context:** A multi-tenant SaaS needs stateless API request authentication while still allowing immediate session revocation and protection against stolen refresh tokens.

**Decision:** Hash passwords with Argon2id (`argon2-cffi`). Issue short-lived HS256 JWT access tokens (`15` min) kept in browser memory, paired with opaque rotating refresh tokens stored SHA-256 hashed in `refresh_tokens` and delivered via `HttpOnly`, `SameSite=Lax` cookies. Require a matching `X-CSRF-Token` header on cookie-authenticated endpoints (`/auth/refresh`, `/auth/logout`). If a previously rotated or revoked refresh token is presented again, revoke the entire `family_id`.

**Alternatives:** Long-lived JWTs without refresh rotation (cannot be revoked cleanly) or server-side sessions for every API request (adds DB/Redis lookup overhead on every call).

**Consequences:** Refresh rotation + reuse detection stops replay attacks while keeping normal API calls fast. In local HTTP development `COOKIE_SECURE=false`; production must set `COOKIE_SECURE=true` over HTTPS.
