# ADORA PE-00 — Backend & AI Architecture Discovery Report

## A. Executive Architecture Verdict

**Verdict:** `ADORA PE-00 — BACKEND & AI ARCHITECTURE DISCOVERY COMPLETE / READY FOR OWNER REVIEW`

**Key Discovery (Observed Fact):** ADORA does **not** need a greenfield backend. The repository already contains a well-structured, typed **FastAPI modular monolith** (`services/api/`, Python `>=3.12,<3.14`), a 24-table **PostgreSQL 18 + PostGIS 3.6** baseline (`0001_adora_baseline.sql` + Alembic), implemented **Argon2id/JWT/HttpOnly-cookie authentication** with fail-closed Redis rate limiting, implemented **Catalog + Geospatial (PostGIS)** modules, an authoritative **OpenAPI → TypeScript client pipeline** (`packages/api-client`), existing ORM mappings for `itineraries`, `itinerary_items`, and `ai_generation_logs`, and **`google-genai>=1.46,<2` already declared in `services/api/pyproject.toml:15`**.

**Primary Recommendation (Proposed Design):** Extend the existing `services/api` FastAPI modular monolith (Option A, weighted score `4.85/5.00`) by adding two cohesive modules — `app/modules/atelier/` (Gemini orchestration, deterministic feasibility validator, deterministic VND pricing engine, saved journey revisions) and `app/modules/knowledge/` (curated Đà Lạt provenance & editorial metadata) — backed by one additive sequential Alembic migration (`0002_atelier_and_provenance.py`).

Supporting technical specifications created in this package:
- System architecture, cloud design & ADRs 1–10: `docs/architecture/ADORA_PE00_SYSTEM_ARCHITECTURE.md`
- Atelier contract map, travel data policy, ERD & REST API contracts: `docs/architecture/ADORA_PE00_DATA_AND_API_CONTRACTS.md`
- Gemini orchestration, feasibility validator, VND pricing, security, cost & 25-case eval: `docs/architecture/ADORA_PE00_AI_ORCHESTRATION_AND_SECURITY.md`
- Critical-path delivery roadmap (Plans A/B/C & PE-01 criteria): `docs/planning/ADORA_PE00_MVP_DELIVERY_ROADMAP.md`

---

## B. Repository & Git Baseline (Observed Facts)

Inspected on `2026-11-24` via read-only Git commands before branching:

| Reference | Full SHA | Status |
| --- | --- | --- |
| Local `main` | `3a28b222345679445f878c182b265e0234f574e0` | Post-CXP-05B merge (`559e97c90cf7e2c93e1d81dd354f18ee5032dde5`) + CXP-05B report commit |
| `origin/main` & live `refs/heads/main` | `3a28b222345679445f878c182b265e0234f574e0` | Synced with local `main` |
| Discovery docs branch | `feature/adora-pe00-architecture-discovery` | Branched cleanly from `3a28b222345679445f878c182b265e0234f574e0` |
| Worktree topology | Single authoritative workspace (`F:/Coding/Adora System Mega Project/adora-system`) | Preserved per WSC-01 |
| Protected untracked archive | `docs/reports/assets/unrestricted-creative.zip` | Untouched, unstaged |

---

## C. Current System Inventory (Observed Facts)

| System | Observed Implementation | Source Location | Current Maturity | Reusable? | Gap |
| --- | --- | --- | --- | --- | --- |
| **Monorepo & Tooling** | pnpm `12.16.1` workspace (`apps/*`, `packages/*`), Node `24.19.0`, Python `.venv` scripts, GitHub Actions CI (`javascript` + `api` jobs) | `package.json:1-34`, `pnpm-workspace.yaml:1-27`, `.github/workflows/ci.yml:1-100` | Implemented and tested | **Yes** | Add CI job/step for AI offline eval suite |
| **Web Frontend & Cinematic Experience** | Next.js 16.4.6 + React 19.3 + Tailwind v4; CXP-03 6-Movement homepage; CXP-05 First Letter entrance; CXP-04F official Personal Journey Atelier | `apps/web/src/app/page.tsx`, `apps/web/src/components/concierge/*`, `apps/web/src/components/entrance/*` | Implemented and tested | **Yes (Preserve UI)** | Atelier currently runs purely on client reducer/fixtures; no live backend API calls or auth/save UI |
| **Mobile Client** | Expo SDK 58 / React Native 0.88.1 / Expo Router / `expo-secure-store` | `apps/mobile/package.json:1-52` | Scaffold only | **Deferred (Plan A)** | Out of MVP critical path unless schedule extends |
| **Shared API Client** | OpenAPI-to-TS contract generator (`pnpm api:generate`) + thin `createApiClient` | `packages/api-client/src/index.ts:1-26`, `schema.d.ts` | Implemented and tested | **Yes** | Needs typed Atelier/Itinerary client methods after PE-02 OpenAPI export |
| **FastAPI Backend Core** | FastAPI `0.119+`, CORS allowlist, RequestContext middleware, error handlers, `/api/v1/health`, `/api/v1/ready` (DB + Redis checks) | `services/api/app/main.py:1-47`, `services/api/app/core/config.py:1-73`, `services/api/app/api/routes/readiness.py:1-51` | Implemented and tested | **Yes** | Add Gemini config fields (`GEMINI_API_KEY`, model IDs, token caps) |
| **Identity & Access** | Argon2id (`pwdlib`), pinned HS256 JWT (`iss`/`aud`/`jti`), SHA-256 `refresh_sessions`, HttpOnly cookie + Origin check, RBAC (`traveler`/`partner`/`admin`), fail-closed Redis `AuthRateLimiter`, web helper `auth-session.ts` | `services/api/app/modules/identity/*`, `services/api/app/infrastructure/rate_limit.py:1-53`, `apps/web/src/lib/auth-session.ts:1-59` | Implemented and tested | **Yes** | No login/register modal in `apps/web` yet; add AI-specific rate-limit scopes |
| **Catalog & Geospatial** | Public/admin CRUD for `destinations`, `places`, `place_media`, `service_offers`; PostGIS `ST_DWithin`/`ST_Distance` `/places/nearby`; web `getHomepageCatalog` live/partial/fallback client | `services/api/app/modules/catalog/*`, `services/api/app/modules/geospatial/*`, `apps/web/src/lib/catalog.ts:1-55` | Implemented and tested | **Yes** | Only 4 demo-seeded places in `seed.py:37-42`; lacks provenance/license tables & curated Đà Lạt dataset |
| **Database & ORM** | Immutable `0001_adora_baseline.sql` (24 tables in schema `adora`) + Alembic `0001_adora_baseline.py` + SQLAlchemy 2.0 async models incl. `Itinerary`, `ItineraryItem`, `AIGenerationLog`, `IdempotencyRequest`, `AuditLog` | `infrastructure/db/sql/0001_adora_baseline.sql:10-360`, `services/api/app/domain/models/*.py` | Implemented and tested | **Yes** | Missing `atelier_sessions`, `atelier_messages`, `itinerary_revisions`, `data_sources`, `place_provenance`, `pricing_profiles` (needs `0002` migration) |
| **Local Infra** | Docker Compose with `postgis/postgis:18-3.6` and `redis:7.4-alpine` | `compose.yaml:1-48`, `.env.example:1-24` | Implemented and tested | **Yes** | Cloud hosting configs not yet provisioned |
| **Gemini AI & Itinerary Engine** | `google-genai>=1.46,<2` listed in `services/api/pyproject.toml:15`, **0 imports in `services/api/app/`** | `services/api/pyproject.toml:15` | **Missing** (dependency declared only) | **SDK Ready** | Entire `atelier` module (Gemini adapter, validator, pricing, conversations, saved trips) must be built |
| **Curated Travel Data** | Editorial web fixtures (`DESTINATIONS`, `TRIPS` in Đà Lạt) + 4 placeholder rows in `seed.py` | `apps/web/src/lib/demo/*`, `services/api/app/modules/catalog/seed.py:30-185` | Prototype or fixture only | **Partial (copy inspiration only)** | Needs 15–50 verified real Đà Lạt records with explicit 6-tier provenance & licensed media |

---

## D. Existing Backend, Database, Auth & API Findings (Observed Facts)

1. **Auth & Security Foundations**: `services/api/app/modules/identity/router.py:109-201` already implements `/register`, `/login`, `/refresh`, `/logout`, and `/me` with strict Argon2id hashing, DB-backed active-status/role checks (`dependencies.py:31-79`), and fail-closed Redis rate limiting (`rate_limit.py:32-53`). `apps/web/src/lib/auth-session.ts:1-59` already implements browser in-memory access token + `credentials: "include"` refresh flow.
2. **Pre-Modeled Itinerary & Governance Tables**: `services/api/app/domain/models/itinerary.py:28-153` already defines `adora.itineraries` (`user_id`, `destination_id`, `start_date`, `end_date`, `budget_vnd`, `status`, `source IN ('manual','ai')`), `adora.itinerary_items` (`place_id`, `offer_id`, `day_index`, `sort_order`, `planned_start_at`, `planned_end_at`, `estimated_cost_vnd`), and `adora.ai_generation_logs` (`model_id`, `request_hash`, `input_summary`, `output_metadata`, `validation_status`, `latency_ms`, `error_code`). `governance.py:26-81` already defines `adora.idempotency_requests` and `adora.audit_logs`.
3. **Database Governance Invariant (`AGENTS.md`)**: `0001_adora_baseline.sql` is immutable after application; all schema additions must be sequential Alembic revisions (`0002_...`), imported into `app/domain/models/__init__.py`, and verified with `pnpm db:audit`.

---

## E. Atelier Integration Contract Findings (Observed Facts + Proposal)

Auditing `apps/web/src/lib/concierge-atelier/types.ts:7-149` and `engine.ts:26-1045` confirms the frontend was deliberately built for seamless live-AI replacement:
- Five phases (`invitation`, `discovery`, `interpretation`, `reveal`, `refinement`), 6 preference keys (`intention`, `companions`, `destination`, `duration`, `budget`, `accessibility`), 3 provenance states (`confirmed`, `inferred`, `missing`), 5 refinements (`slower-pace`, `lower-budget`, `toggle-duration`, `coffee-culture`, `group-four`), `RevisionSummary`, and `AtelierCostBreakdown` map 1-to-1 to backend DTOs.
- **Source-of-Truth Policy (Proposed)**: PostgreSQL (`atelier_sessions` + `atelier_messages` + `itinerary_revisions`) becomes authoritative for session state and itineraries; `ConciergeProvider` (`concierge-provider.tsx:97-327`) keeps UI-only state (`isOpen`, `activeDay`, `mobileView`, `draft`) local while hydrating domain projections from FastAPI. Full 10-operation contract map is documented in `docs/architecture/ADORA_PE00_DATA_AND_API_CONTRACTS.md` (Section 1).

---

## F. Recommended Architecture (Proposed Design)

- **Primary Strategy (Option A)**: Extend `services/api` FastAPI modular monolith (`4.85/5.00` vs. `3.10` for new TS backend and `3.35` for separate Python microservice).
- **New Modules**: `services/api/app/modules/atelier/` (sessions, turns, Gemini adapter, feasibility validator, VND pricing engine, saved journeys) and `services/api/app/modules/knowledge/` (curated provenance & admin import).
- **Retrieval Architecture**: Deterministic PostgreSQL + PostGIS filtering over active curated Đà Lạt records — **no vector database / embedding RAG pipeline in MVP** (faster, zero hallucination, \$0 extra infra for 20–80 places).
- Full diagrams, module boundaries, and ADRs 1–10 are in `docs/architecture/ADORA_PE00_SYSTEM_ARCHITECTURE.md`.

---

## G. Gemini Provider Strategy (Verified Docs 2026-11-24 + Proposal)

- **SDK**: Server-only `google-genai` Python SDK (`GEMINI_API_KEY` via `SecretStr`, never browser-visible).
- **Model Routing (Env-Configurable)**:
  - `FAST` (`gemini-3.5-flash-lite`, ~\$0.30/1M in, ~\$2.50/1M out): Vietnamese NLU extraction & refinement classification.
  - `PLANNER` (`gemini-3.8-flash`, ~\$0.75–\$1.50/1M in, ~\$3.75–\$7.50/1M out): Grounded itinerary composition & single bounded repair.
  - *(Legacy `gemini-2.5-flash` / `gemini-2.5-pro` are deprecated and auto-routed as of 2026-11-24 — do not hardcode them.)*
- **Orchestration Pattern**: Sequential Pydantic Structured Output pipeline (`Extract → PostGIS Retrieve → Constrained Propose → Deterministic Validate → Max 1 Repair → Deterministic VND Price → Atomic Persist`) rather than open-ended tool loops, compensating for Gemini constrained-decoding keyword gaps (`uniqueItems`, `minContains`).
- **Privacy Requirement**: **Paid Tier Gemini API is mandatory** before any real-user/public demo (Free Tier permits Google data collection and human review for training). Full details & official citations (`ai.google.dev`) are in `docs/architecture/ADORA_PE00_AI_ORCHESTRATION_AND_SECURITY.md` (Section 1).

---

## H. Trustworthy Travel Data Strategy (Verified Licensing 2026-11-24 + Proposal)

- **Initial Geography**: Đà Lạt, Lâm Đồng, Việt Nam (Pilot: 15–25 verified places; Graduation MVP target: 35–60 places).
- **6-Tier Authenticity Classification**: `verified_fact`, `source_backed_stale_risk`, `curated_editorial`, `illustrative_estimate`, `simulated_operation`, `unverified_unknown`.
- **Licensing Compliance**:
  - **Rejected**: Scraping or warehousing Google Places / OTA listings (Google Maps Platform ToS prohibits caching names/addresses/hours/photos; `place_id` only indefinitely, lat/lng max 30 days).
  - **Adopted**: OpenStreetMap (ODbL — persistent PostGIS storage permitted with `© OpenStreetMap contributors` attribution) + official Lâm Đồng tourism / venue primary facts + independently authored ADORA Vietnamese editorial copy + explicitly licensed/original WebP media in cloud object storage.
- Full curation, deduplication (`ST_DWithin < 75m`), freshness expiry, and admin import workflow are in `docs/architecture/ADORA_PE00_DATA_AND_API_CONTRACTS.md` (Section 2).

---

## I. Database & Domain Model (Proposed Design)

- Preserves immutable `0001_adora_baseline.sql` (24 tables).
- Sequential Alembic revision **`0002_atelier_and_provenance.py`** adds: `data_sources`, `place_provenance`, `pricing_profiles`, `atelier_sessions`, `atelier_messages`, `itinerary_revisions`, plus additive columns on `place_media`, `itineraries`, and `ai_generation_logs`.
- Transaction discipline: never hold a PostgreSQL connection open across external Gemini HTTP calls. Full ERD & ownership rules are in `docs/architecture/ADORA_PE00_DATA_AND_API_CONTRACTS.md` (Section 3).

---

## J. Itinerary Feasibility & Deterministic VND Cost Validation (Proposed Design)

- **Feasibility Validator (`validator.py`)**: Enforces 100% active PostgreSQL `place_id` grounding, exact day count, zero duplicate places, monotonic time blocks, opening-hour compatibility, pace density (`<= 3` stops/day when slow), accessibility exclusions (`gentle-walk`), PostGIS geodesic distance sanity (`ST_Distance`, explicitly disclosed as straight-line approximation rather than driving time), and budget compliance — with **max 1 bounded Gemini repair call**.
- **Pricing Engine (`pricing.py`)**: 100% deterministic integer VND arithmetic (`accommodation`, `transport`, `activities`, `food`, `8% buffer`) guaranteeing `total_vnd == sum(items)` and `per_person_vnd == round(total/n)`, permanently labeled *"Chi phí ước tính minh hoạ — không phải báo giá trực tiếp"*. Full rules are in `docs/architecture/ADORA_PE00_AI_ORCHESTRATION_AND_SECURITY.md` (Sections 2–3).

---

## K. API Design (Proposed Design)

13 OpenAPI-typed endpoints under `/api/v1/atelier/*`, `/api/v1/itineraries/*`, `/api/v1/destinations/{slug}/places`, and `/api/v1/admin/knowledge/import`, with `Idempotency-Key` support backed by `adora.idempotency_requests`, strict JWT owner enforcement on saved trips, and clean `422`/`429`/`503` error envelopes. Full table and JSON schemas are in `docs/architecture/ADORA_PE00_DATA_AND_API_CONTRACTS.md` (Section 4).

---

## L. Security Threat Model (Proposed Controls)

12 mapped threats (Gemini key exposure, auth bypass, BOLA, direct/indirect prompt injection, token spend amplification, PII leakage, SQLi, SSRF, duplicate writes, upstream outages, dependency CVEs) with preventive controls, detection, recovery, and required verification tests. Mandatory pre-demo controls are highlighted in `docs/architecture/ADORA_PE00_AI_ORCHESTRATION_AND_SECURITY.md` (Section 4).

---

## M. Infrastructure & Cost Model (Provisional Design)

- Maps cleanly to the owner's 5 provided resources (Frontend host, FastAPI host with `>=45s` timeout, Cloud PostgreSQL with **PostGIS 3.x**, Backend-only Paid Tier Gemini API, Cloud Object Storage CDN) + small managed Redis (existing `readiness.py` dependency).
- **Estimated Gemini Cost**: **~\$0.02 – \$0.04 USD per complete 5-state Atelier journey** (Local dev ~\$4–\$8/mo; Defense demo ~\$2–\$4 total; Small public MVP 1,500 journeys/mo ~\$30–\$60/mo).
- **Hard Request-Blocking Guards**: `max_output_tokens`, Redis per-user/IP windows, and global `ADORA_AI_DAILY_TOKEN_CAP` (distinct from passive billing alerts). Full model in `docs/architecture/ADORA_PE00_AI_ORCHESTRATION_AND_SECURITY.md` (Section 5) and `docs/architecture/ADORA_PE00_SYSTEM_ARCHITECTURE.md` (Section 4).

---

## N. AI Evaluation Framework (Proposed Design)

25 objective evaluation test cases (`E01–E25`) spanning Vietnamese NLU, provenance distinction, grounding, hallucinated-ID rejection, VND arithmetic, feasibility, pace, refinement consistency, negation/unsupported handling, prompt injection, BOLA isolation, and Gemini outage recovery — plus 5 structured graduation defense scenarios distinguishing live Gemini, live PostgreSQL, verified facts, illustrative estimates, and clearly badged offline replay contingencies (`docs/architecture/ADORA_PE00_AI_ORCHESTRATION_AND_SECURITY.md`, Section 6).

---

## O. Graduation MVP Scope (Proposed Design)

- **In Scope**: Đà Lạt curated knowledge base (15–50 real places with 6-tier provenance & OSM/official citations), live Gemini-powered Personal Journey Atelier (5 states), deterministic feasibility + VND pricing engine, user auth + saved journeys + revision history, AI observability (`ai_generation_logs`), evaluation suite.
- **Explicitly Deferred (Post-Graduation)**: Live hotel/taxi partner onboarding, real-time inventory holds, commercial payment processing, vouchers, admin web CMS (CLI import used in MVP), Expo mobile AI UI (Plan A stretch only).

---

## P. Critical-Path Implementation Plan (Proposed Design)

Three adaptable plans in `docs/planning/ADORA_PE00_MVP_DELIVERY_ROADMAP.md`:
- **Plan C (Minimum Defensible Demo, ~2.5–3.5 weeks)**: 15–20 Đà Lạt places + live Gemini Atelier + save/reload + core security + eval suite.
- **Plan B (Recommended Accelerated MVP, ~4.5–6 weeks)**: Plan C + 35–50 places + CDN media + revision viewer + optional SSE progress + cloud deployment + full thesis metrics.
- **Plan A (Full MVP, ~7–9+ weeks)**: Plan B + second destination (Hội An) + admin web curation + Expo saved-trip viewer.

---

## Q. Risks & Open Decisions

| # | Item | Type | Impact & Mitigation |
| --- | --- | --- | --- |
| 1 | **PostGIS 3.x & Managed Redis availability on chosen cloud hosts** | Open Decision (**PROVISIONAL**) | Confirm cloud PostgreSQL supports PostGIS (`geoalchemy2`) before provisioning; provision small managed Redis (or enable documented Postgres fallback for AI quotas). |
| 2 | **Curated Đà Lạt data verification effort & photo licensing** | Implementation Risk | Start with tight 15–20 place pilot in PE-01 before expanding to 40–50 places; enforce explicit `license_code` on every asset. |
| 3 | **Gemini Paid Tier billing & exact model pricing/quotas** | Open Decision | Confirm owner's AI Studio Paid Tier (zero training) and exact unit prices for `gemini-3.5-flash-lite` & `gemini-3.8-flash` before PE-02 live testing; keep model IDs env-configurable. |
| 4 | **Exact remaining graduation defense deadline** | Open Decision | Select Plan C, Plan B, or Plan A once defense date is locked. |
| 5 | **Physical iOS Safari / Android Chrome verification** | Carried Risk (CXP-04F/05B) | Schedule hardware spot-check during PE-04 staging deployment. |

---

## R. Immediate Next Engineering Checkpoint

**Recommended Next Phase: `PE-01` — Migration `0002`, Deterministic Feasibility/Pricing Core & Pilot Đà Lạt Seed**
- Scope: Create Alembic `0002_atelier_and_provenance.py` + ORM models, build and unit-test `app/modules/atelier/pricing.py` & `validator.py`, curate and idempotently import 15–20 verified Đà Lạt places with 6-tier provenance.
- Objective Gate: `alembic upgrade head`, `pnpm db:audit`, `ruff`, `mypy --strict`, and `pytest services/api/tests` exit `0` — zero cloud credentials required yet.

---

## S. Exact Files Created / Modified

**Created (Documentation Only — 5 files):**
1. `docs/reports/ADORA_PE00_BACKEND_AI_ARCHITECTURE_DISCOVERY_REPORT.md`
2. `docs/architecture/ADORA_PE00_SYSTEM_ARCHITECTURE.md`
3. `docs/architecture/ADORA_PE00_DATA_AND_API_CONTRACTS.md`
4. `docs/architecture/ADORA_PE00_AI_ORCHESTRATION_AND_SECURITY.md`
5. `docs/planning/ADORA_PE00_MVP_DELIVERY_ROADMAP.md`

**Modified Application Code, Dependencies, Schemas, Cloud Services, or Live APIs:** **None (`0` files).**

---

## T. Final Git Status

- Active branch: `feature/adora-pe00-architecture-discovery`
- Local `main` & `origin/main`: untouched at `3a28b222345679445f878c182b265e0234f574e0`
- Untracked files: only protected `docs/reports/assets/unrestricted-creative.zip`
- No push, merge into `main`, deployment, migration, or live Gemini API call performed.
