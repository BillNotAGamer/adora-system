# ADORA PE-00 — System Architecture, Cloud Deployment & ADRs

**Status:** Proposal (Discovery Only — No Code, Schema, or Infrastructure Modified)  
**Date:** 2026-11-24  
**Baseline HEAD:** `3a28b222345679445f878c182b265e0234f574e0` (`main`)

---

## 1. Backend Architecture Decision (Phase C)

### 1.1 Options Evaluated Against Repository Evidence

Observed repository facts anchor this decision:
- `services/api/` is an already-implemented modular-monolith **FastAPI (`>=0.119,<1`) / Python 3.12 / SQLAlchemy 2.0 async (`psycopg[binary]`) / PostGIS (`geoalchemy2`) / Alembic (`0001_adora_baseline.sql`, 24 tables in schema `adora`) / Redis 7.4** service (`services/api/pyproject.toml:1-26`, `services/api/app/main.py:21-47`).
- `services/api/pyproject.toml:15` already declares `google-genai>=1.46,<2`.
- `services/api/app/modules/` already implements `identity` (Argon2id, HS256 JWT, SHA-256 refresh sessions, HttpOnly cookies, Origin check, Redis fail-closed rate limiting), `catalog` (destinations, places, media, offers), `geospatial` (PostGIS `ST_DWithin` / `ST_Distance`), and `partner`.
- `services/api/app/domain/models/itinerary.py:28-153` already maps `adora.itineraries`, `adora.itinerary_items`, and `adora.ai_generation_logs`.
- `packages/api-client/` generates TypeScript types (`schema.d.ts`) directly from FastAPI OpenAPI via `pnpm api:generate` (`package.json:27-28`).

**Options:**
- **Option A (Recommended MVP):** Extend the existing `services/api` FastAPI modular monolith by adding cohesive `atelier` and `knowledge` modules + Alembic revision `0002`.
- **Option B (Rejected):** Build a new TypeScript backend (`apps/api` or Next.js Route Handlers + Prisma/Drizzle) inside the monorepo.
- **Option C (Rejected):** Keep `services/api` for CRUD/auth and add a separate Python/FastAPI AI microservice.

### 1.2 Weighted Decision Matrix (1–5 scale; higher is better)

| Criterion | Weight | Option A: Extend `services/api` (FastAPI Monolith) | Option B: New TypeScript Backend | Option C: Separate Python AI Microservice |
| --- | --- | --- | --- | --- |
| Compatibility with existing repository & DB (`0001_adora`) | 20% | **5.0** (Native SQLAlchemy/PostGIS/Alembic) | 2.0 (Must rebuild ORM, auth, PostGIS queries) | 3.5 (Duplicates service bootstrap & auth validation) |
| Development speed under graduation schedule | 20% | **5.0** (Zero boilerplate; starts on PE-01 vertical slice immediately) | 2.5 (Weeks lost re-implementing identity + catalog) | 3.0 (Extra inter-service contracts, retries, CORS) |
| Gemini SDK & structured Pydantic validation | 15% | **5.0** (`google-genai` already in `pyproject.toml`, Pydantic v2 native) | 4.0 (`@google/genai` + Zod works well) | 5.0 (Same SDK, extra network hop) |
| Auth, PostgreSQL & PostGIS integration | 15% | **5.0** (Direct in-process DB transaction + `get_current_principal`) | 2.5 (Re-implements Argon2/JWT/refresh cookies) | 3.0 (Token forwarding or shared DB coupling) |
| Type sharing with Next.js (`apps/web`) & Expo | 10% | **4.0** (Authoritative OpenAPI → `packages/api-client`) | 5.0 (Direct TS imports) | 3.5 (Two OpenAPI specs or BFF proxy) |
| Operational simplicity, hosting & cost | 10% | **5.0** (1 backend host + 1 DB + 1 Redis) | 4.5 (1 host, but abandons existing API) | 2.0 (2 backend hosts, service discovery, double cold starts) |
| Streaming (SSE) & testability | 10% | **4.5** (FastAPI `StreamingResponse` + existing `pytest-asyncio`) | 4.5 (Web Streams + Vitest) | 3.5 (Cross-service streaming proxy) |
| **Weighted Total** | **100%** | **4.85 / 5.00** | **3.10 / 5.00** | **3.35 / 5.00** |

**Primary Recommendation:** **Option A — Extend `services/api` FastAPI Modular Monolith.**  
**Contingency Plan:** If the selected cloud backend host cannot provision managed Redis in time for a graduation demo, retain Option A with an explicit `ADORA_AI_RATE_LIMIT_BACKEND=postgres` fallback for AI quotas while keeping auth rate limiting backed by a small managed Redis tier (e.g., Upstash/managed Redis) or documenting the non-production local override strictly for offline demo use.

---

## 2. System Context & Container Diagrams

```mermaid
flowchart LR
  User["Traveler / Defense Reviewer\n(Desktop & Mobile Browser)"]
  Web["apps/web\nNext.js 16 (Frontend Hosting)\nCXP-03 Home · CXP-05 Entrance · CXP-04 Atelier"]
  API["services/api\nFastAPI Modular Monolith (Backend Hosting)\nIdentity · Catalog · Geospatial · Knowledge · Atelier"]
  DB["Cloud PostgreSQL 18 + PostGIS 3.6\nSchema: adora (0001 + 0002)"]
  Redis["Redis 7.4\nAuth & AI Rate Limiting"]
  Gemini["Google Gemini API\n(Backend-Only Server SDK)"]
  Media["Cloud Object Storage / CDN\nCurated Place & Editorial Media"]

  User -->|"HTTPS"| Web
  Web -->|"HTTPS REST + SSE + HttpOnly Cookie\n(packages/api-client)"| API
  Web -->|"HTTPS GET (Public CDN)"| Media
  API -->|"TLS Async SQLAlchemy (psycopg)"| DB
  API -->|"TLS Rate-Limit Counters"| Redis
  API -->|"HTTPS Server-Only (GEMINI_API_KEY)"| Gemini
  API -.->|"Signed/Managed Media Keys"| Media
```

### Backend Module Boundaries Inside `services/api/app/`

```mermaid
flowchart TD
  Router["app/api/router.py (/api/v1)"]
  Identity["modules/identity (Existing)\nAuth · JWT · Refresh · RBAC"]
  Catalog["modules/catalog (Existing)\nDestinations · Places · Media · Offers"]
  Geo["modules/geospatial (Existing)\nPostGIS ST_DWithin / Distance"]
  Knowledge["modules/knowledge (Proposed)\nCurated Da Lat Provenance · Editorial Metadata · Admin Import"]
  Atelier["modules/atelier (Proposed)\nConversations · Orchestrator · Validator · Cost Engine · Saved Trips"]
  AIAdapter["modules/atelier/ai_provider.py (Proposed)\ngoogle-genai Adapter · Model Router · Budgets"]

  Router --> Identity
  Router --> Catalog
  Router --> Geo
  Router --> Knowledge
  Router --> Atelier
  Atelier -->|"In-process Read"| Catalog
  Atelier -->|"In-process PostGIS"| Geo
  Atelier -->|"In-process Provenance"| Knowledge
  Atelier -->|"Principal & Ownership"| Identity
  Atelier --> AIAdapter
```

---

## 3. Request Flow, Auth & Secrets Boundaries

1. **Public / Anonymous Discovery vs. Authenticated Persistence**:
   - **Anonymous (or signed-in) planning trial**: Supported via an opaque server-issued `conversation_token` (or optional guest session bound to IP/rate-limit) for the first live Atelier demo so visitors can test planning immediately without a registration wall, **OR** authenticated via `Authorization: Bearer <access_token>` from existing `/api/v1/auth/login` (`apps/web/src/lib/auth-session.ts:27-35`).
   - **Saved Journeys & Revision History**: Strictly require `get_current_principal` (`services/api/app/modules/identity/dependencies.py:31-61`); every query filters by `user_id == principal.user.id` (prevents BOLA/IDOR).
2. **Secrets Management Boundary**:
   - `GEMINI_API_KEY`, `JWT_SIGNING_KEY`, `DATABASE_URL`, `REDIS_URL`, and `MEDIA_STORAGE_SECRET_KEY` live **exclusively** in backend environment secrets (`services/api/app/core/config.py`).
   - Browser-exposed `NEXT_PUBLIC_API_BASE_URL` and `NEXT_PUBLIC_MEDIA_BASE_URL` contain zero credentials (`AGENTS.md`).
3. **CORS & Cookie Policy**:
   - Exact allowlisted frontend origin in `ADORA_CORS_ORIGINS` (wildcard `*` is already forbidden by `Settings.validate_security_settings` at `services/api/app/core/config.py:64-65`).
   - Cross-site production deployments require `ADORA_AUTH_COOKIE_SECURE=true` and `ADORA_AUTH_COOKIE_SAMESITE=none` (if frontend and API are on different eTLD+1 domains) or `lax` (preferred if mounted under a shared parent domain such as `adora.example` + `api.adora.example`).

---

## 4. Cloud Infrastructure & Deployment Design (Phase K — Provisional)

Designed strictly against the five owner-provided resources (vendor-neutral):

| Resource | Responsibility | Key Technical Requirements |
| --- | --- | --- |
| **1. Frontend Hosting** | Serve `apps/web` (Next.js 16, PPR + static pages) | Preserves CXP-03/CXP-05 static/PPR delivery; sets `NEXT_PUBLIC_API_BASE_URL` and `NEXT_PUBLIC_MEDIA_BASE_URL`; zero server-side Gemini keys. |
| **2. Backend API Hosting** | Run `services/api` (`uvicorn` ASGI, Python 3.12) | Supports HTTP request timeouts >= 45s (for Gemini + 1 bounded repair); supports streaming SSE (`text/event-stream`) without response buffering; `/api/v1/health` (liveness) & `/api/v1/ready` (readiness). |
| **3. Cloud PostgreSQL** | Primary transactional + spatial store (`PostgreSQL 18 + PostGIS 3.6`) | **PostGIS extension is mandatory** (`geoalchemy2`, `Geography("POINT", srid=4326)` in `0001_adora_baseline.sql`); TLS (`sslmode=require`); connection pool sized to host tier (`pool_size=5, max_overflow=10, pool_pre_ping=True`). |
| **4. Gemini API** | Backend-only LLM inference (`google-genai`) | **Paid Tier required** for any real-user/public demo (no prompt training); strict server-side timeouts, retries, and daily token caps. |
| **5. Cloud Media Storage** | Store curated Đà Lạt place photography | Public-read CDN paths `places/{destination_slug}/{place_slug}/{asset_id}.webp`; immutable cache headers (`Cache-Control: public, max-age=31536000, immutable`); metadata & license attribution stored in PostgreSQL; admin-only upload/delete. |
| **Supporting Cache (Redis)** | Existing fail-closed rate limiter (`AuthRateLimiter`) + AI quotas | Small managed Redis instance with TLS (`rediss://`); required by existing `services/api/app/api/routes/readiness.py:36-39`. |

### Environment Variable Inventory (Names Only — No Secret Values)

- **Backend (`services/api`)**: `DATABASE_URL`, `REDIS_URL`, `ADORA_ENVIRONMENT`, `ADORA_LOG_LEVEL`, `ADORA_CORS_ORIGINS`, `JWT_SIGNING_KEY`, `ADORA_JWT_ISSUER`, `ADORA_JWT_AUDIENCE`, `ADORA_ACCESS_TOKEN_MINUTES`, `ADORA_REFRESH_TOKEN_DAYS`, `ADORA_AUTH_COOKIE_SECURE`, `ADORA_AUTH_COOKIE_SAMESITE`, `GEMINI_API_KEY`, `ADORA_GEMINI_FAST_MODEL`, `ADORA_GEMINI_PLANNER_MODEL`, `ADORA_GEMINI_TIMEOUT_SECONDS`, `ADORA_AI_DAILY_TOKEN_CAP`, `ADORA_AI_USER_RPM`, `ADORA_MEDIA_PUBLIC_BASE_URL`, `ADORA_MEDIA_BUCKET_NAME`, `ADORA_MEDIA_ACCESS_KEY_ID`, `ADORA_MEDIA_SECRET_ACCESS_KEY`.
- **Frontend (`apps/web`)**: `NEXT_PUBLIC_API_BASE_URL`, `NEXT_PUBLIC_MEDIA_BASE_URL`, `NEXT_PUBLIC_ATELIER_MODE` (optional `live | fallback-demo` flag for controlled rollout).

### Migration, Deployment, Rollback & Backup Order
1. **CI Gate** (`.github/workflows/ci.yml`): `pnpm lint:js`, `pnpm typecheck:js`, `pnpm --filter @adora/web test`, `pnpm build`, `ruff`, `mypy`, `pytest` (including Alembic + `db:audit`).
2. **Pre-deploy DB Backup**: Trigger managed PostgreSQL snapshot / `pg_dump --format=custom`.
3. **Run Sequential Migration**: `alembic upgrade head` (applies `0002_...` on top of `0001_adora`; never `create_all()`).
4. **Deploy Backend** -> verify `/api/v1/health` (200) and `/api/v1/ready` (200).
5. **Deploy Frontend** -> smoke-test `/`, `/ai-planner`, and live Atelier vertical slice.
6. **Rollback**: Redeploy previous backend/frontend container images; keep schema migrations expand-and-contract (additive columns/tables first) so rolling back app code does not require destructive down-migrations.

---

## 5. Architecture Decision Records (ADRs 1–10)

| # | Decision | Status | Chosen Option | Key Rationale & Tradeoff |
| --- | --- | --- | --- | --- |
| **ADR-01** | Backend Runtime & Framework | **Proposed** | Extend existing `services/api` FastAPI modular monolith | Reuses 24-table PostGIS schema, Argon2/JWT auth, Redis rate limiting, OpenAPI codegen, and already-installed `google-genai`. Tradeoff: Python backend + TypeScript frontend (mitigated by `pnpm api:generate`). |
| **ADR-02** | AI Provider & Model Routing | **Proposed** | Google Gemini API via `google-genai` with 2 env-configured tiers (`FAST`: `gemini-3.5-flash-lite`; `PLANNER`: `gemini-3.8-flash`) | Locked provider decision; env-configurable model IDs insulate against deprecations (e.g., `2.5-*` deprecation verified 2026-11-24). Tradeoff: exact unit prices/quotas must be confirmed on the owner's AI Studio billing tier. |
| **ADR-03** | Conversation State Ownership | **Proposed** | PostgreSQL (`atelier_sessions`, `atelier_messages`) is source of truth; frontend `AtelierState` becomes a hydrated projection + optimistic UI | Eliminates dual-state drift between client reducer and backend DB; enables saving/resuming journeys across overlay and `/ai-planner`. Tradeoff: requires thin async adapter around existing `ConciergeProvider`. |
| **ADR-04** | Structured Output & Validation | **Proposed** | Sequential Pydantic-constrained Gemini calls + server-side deterministic feasibility validator (NOT open-ended tool-calling loop) | Avoids Gemini constrained-decoding keyword gaps (`uniqueItems`, `minContains`) and multi-turn latency/cost blowups; guarantees every `place_id` exists in PostgreSQL. Tradeoff: less open-ended agent autonomy in exchange for 100% reliability. |
| **ADR-05** | Travel Data Storage & Provenance | **Proposed** | Curated PostgreSQL/PostGIS catalog (`destinations`, `places`, `place_media`) + dedicated provenance tables (`data_sources`, `place_provenance`) with 6-tier authenticity enum | Respects Google Places anti-caching terms; supports ODbL OSM + official tourism + editorial curation with transparent attribution. Tradeoff: requires disciplined manual curation for initial 20–50 Đà Lạt places. |
| **ADR-06** | Curated Retrieval vs. Vector RAG | **Proposed** | Deterministic SQL + PostGIS spatial + tag/category/time-window filtering (NO pgvector/embedding pipeline in MVP) | For 20–80 curated Đà Lạt places, structured SQL + PostGIS filtering is faster, 100% explainable, zero-hallucination, and costs \$0. Vector search deferred until multi-city scale (>500 places). |
| **ADR-07** | Pricing & Budget Engine | **Proposed** | 100% deterministic Python module (`app/modules/atelier/pricing.py`) storing integer VND with explicit `"illustrative-estimate"` provenance | Mirrors & extends existing `computeJourneyCost()` invariants (`total == sum(items)`); prevents LLM arithmetic errors and avoids deceptive live quotes. Tradeoff: requires maintaining reference tier tables per destination. |
| **ADR-08** | Authentication Strategy | **Proposed** | Reuse existing `services/api/app/modules/identity` (Argon2id + HS256 JWT + HttpOnly refresh cookie) + lightweight login/register modal in `apps/web` for saving journeys | Already implemented and tested (`test_identity_integration.py`, `auth-session.ts`). Guest planning allowed with strict rate limits; account required to persist/list saved trips. |
| **ADR-09** | Deployment Boundaries | **Provisional** | 1 Frontend host + 1 FastAPI host + 1 Cloud PostgreSQL/PostGIS + 1 Managed Redis + 1 Object Storage bucket | Fits the owner's 5 declared resources without microservice sprawl. Marked **PROVISIONAL** pending exact vendor selection (must verify PostGIS 3.x support and SSE timeout limits on chosen hosts). |
| **ADR-10** | MVP Scope & Deferrals | **Proposed** | Ship Đà Lạt-first live Gemini Atelier + curated catalog + deterministic feasibility/VND engine + saved trips; defer bookings, payments, live partner portals, vouchers, and mobile AI UI | Aligns with Decision B (no partner onboarding) and Decision D (graduation deadline). Existing `bookings`/`payments`/`vouchers` tables in `0001_adora` remain dormant and ready for post-graduation phases. |
