# ADORA PE-00 — Critical-Path MVP Delivery Roadmap (Phase N)

**Status:** Planning Proposal (Priority-Based — Adaptable to Remaining Graduation Horizon)  
**Date:** 2026-11-24

---

## 1. Guiding Principle: Vertical Slice First

Because the remaining graduation calendar is compressed and the exact final defense date is not yet fixed, delivery is structured around **priority-tiered vertical slices** rather than building isolated horizontal layers (e.g., full CMS, full booking engine, or 100-place catalog before proving Gemini works end-to-end).

### Mandatory First Vertical Slice (Target of PE-01 + PE-02 + PE-03)
`Atelier UI (apps/web)` → `FastAPI (/api/v1/atelier/*)` → `Gemini API (google-genai)` → `PostgreSQL/PostGIS (curated Đà Lạt places)` → `Deterministic Validator & VND Pricing` → `Atelier Canvas UI`

---

## 2. Three Adaptable Execution Plans

*(Effort estimates assume 1 full-time student/engineer working focused weeks; adjust calendar dates once the exact defense deadline is confirmed.)*

### Plan C — Minimum Defensible Graduation Demo (~2.5 – 3.5 focused weeks)
**Goal:** Smallest technically honest, live, end-to-end AI + database system that defends strongly before a rigorous academic committee.
- **Included:**
  - Migration `0002` (curated provenance + `atelier_sessions`/`messages` + `itinerary_revisions` + `pricing_profiles`).
  - Verified pilot dataset: **15–20 real Đà Lạt places** with OSM/official citations & licensed WebP images.
  - Live `services/api/app/modules/atelier/` (`POST /sessions`, `POST /turns`, `POST /generate`, `POST /refine`) powered by `google-genai` (FAST + PLANNER tiers) + deterministic feasibility validator (max 1 repair) + deterministic VND pricing engine.
  - Wire existing `ConciergeAtelierExperience` (`apps/web`) to live API via generated `packages/api-client`, keeping existing UI untouched.
  - Basic login/register modal wired to existing `/api/v1/auth/*` + Save & Reload Journey (`POST /itineraries/{id}/save`, `GET /itineraries`).
  - Core security guards (JWT ownership, Paid Tier Gemini, PII scrubbing, Redis/app rate limits, daily token cap, idempotency).
  - Automated offline + targeted live evaluation suite (20+ cases) for defense metrics.
- **Excluded:** SSE streaming, admin web CMS UI (use CLI/JSON import), multi-city beyond Đà Lạt, mobile app AI integration, partner portal, bookings/payments.
- **Demo Capability:** Executes all 5 graduation defense scenarios live against real Gemini + real PostgreSQL.

### Plan B — Accelerated MVP (Recommended Default Target, ~4.5 – 6 focused weeks)
**Goal:** Complete, polished graduation MVP with strong UX resilience, revision history, media CDN, and cloud deployment.
- **Everything in Plan C, PLUS:**
  - Expanded curated Đà Lạt dataset: **35–50 verified places** with cloud object storage CDN media & attribution display in Atelier cards.
  - Revision history viewer in Atelier ("Xem các phiên bản trước") + rollback to prior revision.
  - Optional SSE progress status stream on `/generate` & `/refine` (`Đang hiểu sở thích → Đang tìm địa điểm Đà Lạt → Đang kiểm tra lịch trình`).
  - Dedicated cloud staging/demo deployment across all 5 owner infrastructure resources + automated CI checks + backup/restore drill.
  - Full 25–30 case AI evaluation report with latency, token cost, schema pass-rate, and grounding-rate metrics for the thesis document.
- **Excluded:** Live commercial bookings, payment gateways, partner self-service portal, Expo mobile AI UI.

### Plan A — Full Graduation MVP (~7 – 9+ focused weeks, only if schedule permits)
**Goal:** Broad platform polish for extended timeline.
- **Everything in Plan B, PLUS:**
  - Second curated destination (e.g., Hội An — 20–30 verified places) proving multi-destination scalability.
  - Minimal admin curation page in `apps/web` for verifying stale places and importing media.
  - Thin Expo mobile (`apps/mobile`) saved-itinerary viewer consuming the same OpenAPI contract.
  - Richer observability dashboard (daily token spend, repair rate, latency percentiles).

---

## 3. Phased Engineering Checkpoints (Post PE-00)

| Phase | Scope | Key Deliverables | Critical-Path Dependencies | Objective Quality Gate |
| --- | --- | --- | --- | --- |
| **PE-01 (NEXT)** | **Schema `0002` + Deterministic Domain Core + Pilot Đà Lạt Seed** | Alembic `0002_atelier_and_provenance.py`; ORM models; `pricing.py`; `validator.py`; 15–20 verified Đà Lạt places JSON + idempotent import script | Approved PE-00 architecture | `alembic upgrade head`, `db:audit`, `pytest` covering 100% pricing invariants & feasibility rules, `mypy`/`ruff` 0 errors |
| **PE-02** | **Gemini Provider Adapter + Atelier API Vertical Slice** | `ai_provider.py` (`google-genai`), `atelier` router/service/repo (`/sessions`, `/turns`, `/generate`, `/refine`), rate limits, daily token cap, `Idempotency-Key`, `pnpm api:generate` | PE-01 + Gemini Paid Tier key (for live smoke only; unit tests mocked) | All mocked & contract `pytest` green; OpenAPI regenerated cleanly; BOLA/injection/outage tests pass |
| **PE-03** | **Atelier Frontend Live Integration + Auth & Saved Journeys** | Wire `ConciergeProvider` / Atelier to live FastAPI via `packages/api-client`; minimal login/save/list-trips drawer; graceful `503`/timeout UI | PE-02 | `pnpm --filter @adora/web test/typecheck/lint/build` green; live browser E2E proves `Atelier → FastAPI → Gemini → PostGIS → Atelier` without breaking CXP-03/CXP-05 |
| **PE-04** | **Curated Data Expansion, Cloud Deployment & AI Evaluation** | Expand to 35–50 Đà Lạt places + cloud media storage; deploy to 5 cloud resources; run 25-case AI evaluation & record thesis metrics | PE-03 + Owner cloud accounts | Live cloud `/ready` 200; >= 95% schema validity & 100% grounding on eval suite; physical iOS/Android smoke check |

---

## 4. Recommended Immediate Next Checkpoint: PE-01

**What to implement FIRST after owner approves PE-00:**
Execute **PE-01 — Database Migration `0002`, Deterministic Feasibility/Pricing Core, and Curated Đà Lạt Pilot Seed** in `services/api`.

**Why PE-01 comes before live Gemini calls:**
1. Locks the exact PostgreSQL schema (`0002`) and curated Đà Lạt `place_id` catalog that Gemini must ground against.
2. Ships and unit-tests the deterministic VND pricing engine (`pricing.py`) and feasibility validator (`validator.py`) before spending a single Gemini token.
3. Requires zero external cloud credentials to build and verify completely locally via Docker Compose (`compose.yaml`).

### Objective Acceptance Criteria for PE-01
- Sequential Alembic revision `0002_atelier_and_provenance.py` applies cleanly on top of immutable `0001_adora` and passes `pnpm db:audit`.
- `app/modules/atelier/pricing.py` passes unit tests proving `total_vnd == sum(items)` and `per_person_vnd == round(total/n)` across all tiers, durations, and traveler counts.
- `app/modules/atelier/validator.py` passes unit tests catching ungrounded `place_id`s, duplicate stops, closed hours, pace overflow, and spatial teleportation.
- Pilot curated dataset of 15–20 real Đà Lạt places imports idempotently with explicit 6-tier `authenticity_tier`, OSM/official citations, and verified WGS84 `(lon, lat)` coordinates.
- `ruff`, `mypy --strict`, and full `pytest services/api/tests` exit `0`.
