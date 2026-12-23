# My Learning Hub — Development Progress Tracker

> **Last Updated:** 2026-12-24  
> **Baseline:** `ARCHITECTURE.md` & `DATABASE.md` Draft v1.5 (Locked)

## Phase Status

| Phase | Status | Notes |
|---|---|---|
| Pre-Code Documentation | **Done** | All 5 baseline specs finalized |
| Phase 1: Local Initialization | **Done** | Git commit `74c1a14`; Python 3.14.5 venv; FastAPI + React/TS/Tailwind PWA verified |
| Phase 1b: DB Models & Migration | **Done** | Git commit `066313a`; 26 SQLAlchemy 2.x models + Alembic `0001_initial_schema` |
| Phase 1c: Live PostgreSQL Validation | **Done** | Git commit `0535be9`; PostgreSQL 17.12 installed (₹0); 18/18 tests passed as `mlh_app` |
| Phase 2: Authentication & Session Security | **Done (Mocked OIDC Verified)** | Google OIDC PKCE + RS256 JWKS verification, `ALLOWED_GOOGLE_SUB`, SHA-256 hashed `user_sessions`, `HttpOnly; SameSite=Lax; Secure` cookies, `Origin` + double-submit `mlh_csrf`/`X-CSRF-Token`, `/api/auth/*`, `/api/health/db`, LoginPage + offline-logout distinction. **Real Google Cloud OAuth credentials not yet configured/tested.** |
| Phase 3: Offline Synchronisation | Pending | `POST /api/sync/push`, `GET /api/sync/pull`, K1/K2 idempotency, C1/C2 conflict resolution, Dexie.js |
| Phase 4: Core Application APIs | Pending | Resources, tracks, roadmaps, accounts, AI chats, tasks, projects, reminders, reviews, search, backup |
| Phase 5: Frontend Integration | Pending | Connect all 13 UI modules to Dexie.js + API |
| Phase 6: Security Audit & ₹0 Deployment | Pending | Cloudflare Pages + Render Free (approval required) |

## Phase 2 Auth & Security Verification (`backend/tests/test_auth.py`)
All 15 auth/CSRF/session tests run against **real PostgreSQL 17.12 (`mlh_app`)** using real ephemeral 2048-bit RSA keys & RS256 JWTs (mocking only Google's HTTP endpoints):
- Successful PKCE login, SHA-256 hashed session & CSRF storage, `HttpOnly` + `SameSite=Lax` + prod `Secure` cookie flags
- Invalid state, invalid nonce, invalid issuer, invalid audience, invalid signature, expired ID token
- Unapproved Google `sub` rejected (`403`) even with matching email; unverified email rejected (`403`)
- Missing authentication (`401`), session expiration (`401`), logout revocation (`401`)
- `Origin` validation, missing/wrong `X-CSRF-Token` (`403`), immutable `google_sub` rejected (`422`), valid preference update (`200`)
- Pre-existing DB session for another `sub` rejected (`403`)
- **Remaining:** Test with real Google Cloud OAuth Client ID/Secret once you choose to create a free Google Cloud project.
