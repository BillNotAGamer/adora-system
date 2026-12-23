# ADORA DEMO-01 — Real-data planning preview

Date: 2026-11-27 (Asia/Bangkok).

## Outcome and baseline

**REAL-DATA PLANNING PREVIEW READY.** All three local customer scenarios function through the production Next.js server, its validated HTTP boundary, FastAPI and the accepted external pilot. This is deterministic reference planning, **not verified live AI**, operational Catalog integration, booking, production deployment or nationwide coverage.

Verified starting branch: `feature/adora-data01-travel-knowledge`.
Starting HEAD: `c70fe9c47b397ef8471338c4f79badfe768f9e8d`.
Parent: `a3fcb8ce82a2431004122e5bc59513fd70f5a9a3`.
Subject: `feat(data): validate controlled regional OSM expansion`.
The commit exists and contains exactly five paths: `tools/travel-data/run_regional.py`, `tools/travel-data/travel_data/regional.py`, `tools/travel-data/travel_data/regional_supervisor.py`, `tools/travel-data/tests/test_regional.py`, and `docs/reports/ADORA_DATA01B_02B_02_CONTROLLED_REGIONAL_VALIDATION_REPORT.md`. Initial working-tree status contained only the protected untracked archive.

Root and web AGENTS.md, installed Next.js page/route documentation, accepted A2 closure, four B02B-01 documents, B02B-02 evidence, Catalog/Atelier contracts and source implementations informed this change. No preceding data-engineering phase was restarted.

## Existing functionality reused and implementation delta

- Preserve the cinematic homepage, entrance, native Atelier overlay, scripted conversation engine, original workspace and illustrative fixture costs. Add one explicit Atelier invitation link to `/ai-planner?mode=reference`; default `/ai-planner` retains its accepted experience. This avoids associating real references with the original scripted prices or invented imagery.
- Reuse the root Concierge provider for anonymous reference inputs/results held only in tab memory across SPA navigation. Reload resets the draft. No localStorage, cookies, account saving or cross-device persistence is added. Pending requests abort when the workspace hides/unmounts; completion cannot write stale results after cancellation.
- Use the existing Playfair Display / Be Vietnam Pro typography, paper/ink/sage/gold palette and Atelier chrome. New styling is scoped to the reference workspace. Native labelled controls, fieldsets, status/error messages, result focus and disclosure details support keyboard use. No new animation system or dependency is introduced.
- FastAPI owns eligibility, geographic grouping and source-output validation in `app.modules.demo_planning`. The anonymous preview routes require an explicit flag and development/test environment. They do not call auth, ORM, Redis, seeders, production data services or model APIs.
- A Next.js POST boundary permits only an explicitly configured loopback HTTP API, rejects cross-origin requests, bounds input/output sizes and upstream time, validates runtime JSON with existing Zod, disables caching and returns sanitized errors. Names are rendered as React text, not HTML. Backend validation errors omit input values.
- FastAPI OpenAPI remains authoritative. Generated client declarations were regenerated without a database. The client build now copies `src/schema.d.ts` into `dist`: TypeScript does not emit input `.d.ts` files, so previously the public declaration referenced a missing file. New Zod schemas validate runtime data; their return types are checked against the generated DTOs.
- Next.js Cache Components requires the query-dependent workspace selector inside Suspense. Production build verified this boundary. An initial browser check exposed Next's normalized `localhost` URL rejecting valid `127.0.0.1` origins; the final check uses the incoming Host rather than forwarded-host claims.
- An initial configuration-gating test revealed that prior Settings validation errors could render environment inputs. `hide_input_in_errors=True` now suppresses those values in exception text; the regression uses synthetic values and isolated settings. No secret is reproduced here, and root `.env` was not edited.

## Knowledge eligibility, coverage and integrity

Read-only source: external `coverage-20261126-final-v2`, preserving its parent `pilot-20261126-final-v1` and accepted boundaries. The 43 B02B-02 engineering references are not used.

| Integrity item | Verified physical SHA-256 / result |
|---|---|
| Parent manifest | `96c2d4c1a7ca1c373ad99634e2216b326925fc776749b0a3d63fc51de8090a94` |
| Final-v2 manifest | `fa7551ff3044a8d755aeaf17eb1f103baacfb7581e10dc6cff42b9db31286159` |
| Final-v2 curated entities | `d589e214096a56406a6ff10b085459d7e47fa723fe6397a7395eceeb9124527b` |
| Parent curated semantic digest | `2410c2acc940b22b1e36f7ddf79508b2863f4a0697988404360ab34d801a3ef2` |
| Accepted policies | All 11 exact physical hashes match manifest expectations and HEAD Git blobs |
| Inputs and outputs | All 31 final-v2 retained inputs, including PBF/COD pins, and both batches' output inventories match |
| Historical replay | Both accepted batches return `replay_identical` |

The adapter checks pinned manifest and selected artifact bytes and the accepted parent link before use. It does not import data into the operational schema. It considers all **1,139 curated entities / 1,141 normalized source records**, retaining namespaced source identities and member lineage. One explicit eligibility decision per curated entity is retained in external `demo01-evidence/eligibility.json`.

Quarantines, missing/invalid coordinates, unresolved province assignments, unresolved identity-review members, absent internal licensing/snapshot evidence and unsupported geographic units are excluded. Potential same-name proximity/source-membership collisions are conservatively excluded from suggestions rather than merged. Accommodation/transport/destination records are assessed but not offered as activities or operational inventory.

There are **407 activity references**: Hanoi 215; Da Lat 54; Da Nang–Hoi An 138. They retain their original quality: 404 R1, three identity-only R2, zero R3. No quality promotion occurs. R2 verified fields, first-party evidence URL/hash/date, independence and uncertainty are retained; coordinates/access are not implied independently verified. Source/member IDs, release snapshots, provider field paths, record IDs, license/version lineage, geometry method and source citations survive the adapter.

These are internal research references. ODbL and provider-specific Overture obligations remain distinct. Mixed-source public/commercial redistribution is **not cleared**. No bulk data or HTML is copied into Git. The UI states this limitation and exposes per-place licenses/provenance; attribution display alone is not asserted to resolve publication rights.

## Planning contract and AI boundary

`preferences → eligible activity references → area grouping → typed proposal → source/duplicate/geographic validation → reference itinerary`.

Inputs: three supported clusters, 1–7 days, culture/nature/discovery interests, slow/balanced/active pace, 1–12 travelers, bounded cumulative daily straight-line grouping distance, optional notes and explicit verified-access/budget requirements. Unsupported requirements return no invented substitutes. Notes remain notes and are explicitly not interpreted. Group capacity and activity intensity are unverified.

The deterministic selector orders stable IDs, cycles geographic areas across days and selects nearby references within the daily geodesic bound, without duplicate places. Da Nang and Hoi An remain separate-day areas; one day for both produces a partial result. Sparse interest coverage leaves slots/days empty. Selection is a simple geographic heuristic, not a road-route or itinerary-feasibility optimizer.

Every visit resolves to an eligible source identity. Visit duration is explicitly a **60-minute planning estimate**. Prices, hours and availability are always null, never zero or fabricated facts. Representative points are not verified entrances. No current operating status, supplier relationship, accessibility guarantee, booking price or real-time availability is implied.

Existing `Provider` / `AIError` abstraction is reused through a dependency seam tested with mocked proposals. Only bounded ID/coordinate/topic data can enter that seam; source prose, labels, URLs and free-text notes cannot become model instructions. Untrusted outputs reject missing/wrong fields, unauthorized IDs, duplicate stops, monetary additions, mixed-area days and unsupported constraints. The HTTP route deliberately uses only the deterministic engine.

The accepted Gemini adapter remains unchanged and synthetic-only. Existing operational `ModelPlan` requires database UUID candidates and separate freshness/pricing eligibility; this dataset is not R3 and does not acquire operational UUIDs. A future live reference-plan transfer schema/privacy review is required before connecting real-source data. **No live provider request was attempted.** Mock compatibility is not evidence of real AI inference or real-world feasibility.

## Three measured customer scenarios

| Scenario | Preferences | Considered entities | Matching eligible references | Result |
|---|---|---:|---:|---|
| Hanoi | 3 days, culture, balanced | 401 | 79 | 9 distinct stops, three Hanoi days |
| Da Lat | 3 days, nature, slow | 231 | 7 | 6 distinct stops, three Da Lat days |
| Da Nang–Hoi An | 3 days, culture, balanced | 507 | 47 | 9 distinct stops; Da Nang / Hoi An / Da Nang |

All three return valid structured `complete` previews: this means requested suggestion slots were filled, not operational feasibility verified. Every displayed source ID belongs to the eligible pool. Per-cluster rejection counts are retained in results; reasons overlap and must not be summed as distinct rejected-entity counts. All 120 original R0 entities remain quarantined in the source.

Source-backed complete JSON examples, eligibility ledger and integrity summary are external under `adora-data-workspace/demo01-evidence/`. No fictional POI, fallback hotel price or hidden identity is inserted. Regeneration replaces the previous result; changing preferences clears stale output. Impossible verified access/budget requests return `unsupported`; insufficient references return `partial`.

## Verification and observed limitations

| Gate / command | Actual result |
|---|---|
| API pytest: `tests/test_demo_planning.py tests/test_atelier_provider.py tests/test_atelier_domain.py tests/test_gemini_serialization.py tests/test_gemini_r2.py -q` | **323 passed**, zero failures/skips; includes 23 new reference/security tests; no DB fixtures or live inference |
| API Ruff check + Ruff format check, changed Python paths | PASS; eight files formatted |
| API strict mypy: `app tests/test_demo_planning.py` | PASS; 74 source files |
| `corepack pnpm@12.16.1 api:generate` and API-client build | PASS; reproducible generated declarations; no DB connection |
| Web typecheck | PASS |
| Web unit tests | **58 passed**, zero failures/skips; three new boundary tests |
| Web ESLint | Exit 0; 16 pre-existing image warnings in unchanged creative-lab components; zero errors |
| Web production build | PASS; 23 generated page entries. Initial restricted font fetch failed; network-enabled existing-font build succeeded. No typography/dependency change |
| `scripts/verify_demo01.mjs`, final production servers | **25 assertions passed** across all three scenarios; zero browser runtime/console errors |
| Unchanged `scripts/verify_cxp04c_integration.mjs` | Exit 0; all six movement entry points preserve scroll, keyboard containment, history/back/forward, standalone route, mobile menu/keyboard simulation, reduced motion, no-JS fallback and eight overflow viewports |
| Travel-data focused suite | **112 passed**, zero failures/skips; inherited regional suite preserved |
| Travel-data Ruff / format / strict mypy | PASS; 31 formatted files / 30 typed files |
| Accepted DATA-01A and DATA-01B-01 replay | Both identical; no batch writes |
| Git whitespace, staged inventory and physical Git blob checks | PASS: exactly 21 allowed paths; all 21 staged blobs match reviewed working bytes; staged whitespace exit 0; archive excluded |

New browser verification checks entry navigation, all scenario identities and unknown-fact disclosures, result focus, Da Nang/Hoi An geography, notes/result retention across SPA navigation, reload reset, motion-off/reduced-motion unsupported state, six widths (360/390/768/1024/1440/1920), origin rejection and browser errors. Screenshot evidence was visually inspected at mobile and desktop. Initial browser attempts are retained: sandbox Chrome CDP closure and early test hydration/origin failures were not counted as passes. Final `browser-final/browser-results.json` passes. Real-device keyboards, physical devices and assistive-technology sessions were not verified; desktop Chrome emulation is not such certification.

All screenshots/recordings/Chrome profiles remain external. CXP regression evidence includes the decoded desktop/mobile recordings and `cxp04f_evidence_manifest.json`. No historical screenshot was regenerated. Frontend has no separate configured format command; ESLint, TypeScript, production compilation and whitespace checks cover the changed TS/CSS. No dependencies or lockfiles changed.

## Run locally

Use two independent PowerShell processes from the repository. Settings below are **process-scoped**; root `.env` remains unchanged. The preview performs no database calls; unreachable local DB/Redis settings provide additional isolation for this verification process.

```powershell
$env:ADORA_DEMO_REFERENCE_ENABLED='true'
$env:ADORA_DEMO_KNOWLEDGE_WORKSPACE='F:\Coding\Adora System Mega Project\adora-data-workspace'
$env:ADORA_ENVIRONMENT='development'
$env:ADORA_GEMINI_ENABLED='false'
$env:DATABASE_URL='postgresql+psycopg://adora:unused@127.0.0.1:1/adora_demo_offline'
$env:REDIS_URL='redis://127.0.0.1:1/0'
Set-Location services/api
.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8110 --no-access-log
```

In the second repository-root process, after the API-client and web builds:

```powershell
$env:ADORA_DEMO_API_BASE_URL='http://127.0.0.1:8110'
corepack pnpm@12.16.1 --filter @adora/web start --hostname 127.0.0.1 --port 3115
```

Open `http://127.0.0.1:3115/ai-planner?mode=reference`, or use the new link from the existing Atelier invitation. Missing/changed external artifacts or an unavailable backend give a truthful error, not scripted substitute inventory. Production-environment FastAPI access is disabled even if the preview flag is set.

Reproduce browser verification with `ADORA_WEB_URL` set to that local server and `ADORA_VERIFY_OUTPUT` set to a new external directory, then `node scripts/verify_demo01.mjs`. The unchanged CXP suite accepts `CXP04C_OUTPUT_DIR`, `CXP04C_SCRATCH_DIR` and dedicated CDP ports; direct all evidence outside Git.

## Exact authorized Git inventory

Only these 21 source/test/report paths belong to this checkpoint:

```text
apps/web/src/app/ai-planner/page.tsx
apps/web/src/app/api/reference-planning/route.ts
apps/web/src/components/concierge/concierge-atelier-experience.tsx
apps/web/src/components/concierge/concierge-provider.tsx
apps/web/src/components/planner/reference-planning-workspace.tsx
apps/web/src/components/planner/reference-planning.css
apps/web/src/lib/reference-planning.test.ts
apps/web/src/lib/reference-planning.ts
apps/web/src/lib/reference-session.ts
packages/api-client/package.json
packages/api-client/src/schema.d.ts
scripts/verify_demo01.mjs
services/api/app/api/router.py
services/api/app/core/config.py
services/api/app/modules/demo_planning/__init__.py
services/api/app/modules/demo_planning/knowledge.py
services/api/app/modules/demo_planning/router.py
services/api/app/modules/demo_planning/schemas.py
services/api/app/modules/demo_planning/service.py
services/api/tests/test_demo_planning.py
docs/reports/ADORA_DEMO01_TRAVEL_KNOWLEDGE_AI_PLANNING_REPORT.md
```

The generated `services/api/openapi.json`, build outputs, datasets, spools, logs, browser evidence and root `.env` are not staged. The introducing commit carries the report; its full SHA/parent are recorded in the final handoff and external `demo01-evidence/final-git-state.json`, since a commit cannot embed its own hash. Expected post-commit tracked/staged state is clean, with only `?? docs/reports/assets/unrestricted-creative.zip` remaining.

Protected archive SHA-256 before/after verification: `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`. Archive is untracked, unstaged, unchanged. Source policies and historical reports/batches are preserved. Modified existing frontend files retain HEAD's LF representation; staged blobs must match reviewed working bytes exactly using command-local Git settings.

## Product boundaries and next blocker

Usable now as a local, anonymous, real-data planning preview for the three clusters. Existing auth/booking domains remain intact but are not invoked; there is no invented login, checkout, account save or supplier inventory. The next product decision is review/authorization of real-source AI processing and its source-ID transfer contract, together with operational-data enrichment and source-policy clearance before any public service. More data or a live model alone does not establish R3 eligibility or itinerary feasibility.

Supabase/production DB accesses and writes: **0**. Application DB connections: **0**. Gemini calls: **0**. Migrations, imports, new travel-data acquisition, nationwide jobs, deployments, merge and push: **0**. Existing Google Fonts fetching for the production build was the only required external build-resource access; it is not travel-data acquisition or model inference. No permission is implied for a later phase.
