# ADORA PE-02 — Gemini / Atelier API vertical slice

Date: 2026-11-26 (Asia/Bangkok). **Backend contracts verified against mocked inference and real disposable PostgreSQL/Redis. Live Gemini validation pending.** No claim of production-ready live AI, frontend integration or cloud deployment.

## 1. Executive verdict

Implemented five registered authenticated Atelier endpoints, shared typed contracts, an installed-SDK async Gemini adapter, confirmed/inferred preference handling, grounded proposal/one-repair orchestration, deterministic costing/validation, immutable revision persistence, ownership and idempotency controls. Final full suite: **357 passed, 0 failed, 0 skipped**. Source review can proceed; actual model inference and production privacy/deployment acceptance cannot be inferred from mocks.

## 2. Git baseline and ancestry

Initial branch `feature/adora-pe01-deterministic-backend-foundation`, initial HEAD **f9a81f9d026e1eb0b1a68b47529d133b16c6a63a**. Created `feature/adora-pe02-gemini-atelier-api` without overwriting an existing branch. PE-00/01/01R/01D ancestry is retained. Main/origin/main remain **3a28b222345679445f878c182b265e0234f574e0**. Only initial untracked path was protected `docs/reports/assets/unrestricted-creative.zip`.

## 3. Existing backend reuse

Reuses FastAPI's API router, current-principal dependency and error envelope; existing Redis atomic-counter limiter; PE-01 session/message/revision models; existing itineraries, idempotency_requests, audit_logs and ai_generation_logs; unchanged pricing, validator and PostGIS measurement adapter. One metadata registry and original 0001/0002 migrations remain intact. No additional migration, SDK stack, message broker or vector database.

Read root AGENTS and existing architecture/contracts/reports. The current frontend ConciergeProvider uses its accepted Atelier reducer; it was inspected and left unchanged. No legacy UX-1 behavior was reactivated.

## 4. Exact files changed

```text
.env.example
packages/api-client/src/schema.d.ts
services/api/app/api/router.py
services/api/app/core/config.py
services/api/app/modules/atelier/ai_provider.py
services/api/app/modules/atelier/router.py
services/api/app/modules/atelier/schemas.py
services/api/app/modules/atelier/service.py
services/api/tests/test_atelier_api.py
services/api/tests/test_atelier_provider.py
docs/reports/ADORA_PE02_GEMINI_ATELIER_API_VERTICAL_SLICE_REPORT.md
```

The TypeScript declaration is generated, not manually authored. The OpenAPI exporter writes ignored local `services/api/openapi.json`, then the existing generator derives tracked declarations. No package manifests/lockfiles, frontend components, database artifacts or cloud settings changed.

## 5. Provider adapter and SDK

Installed **google-genai 1.75.0**, within the existing `>=1.46,<2` declaration. Inspected installed constructor/configuration fields; no dependency upgrade. Uses `client.aio` async context and `models.generate_content` with JSON/Pydantic response_schema; does not copy the newer interactions API into an older SDK. Async client cleanup is exercised on success/error/cancellation. Output is revalidated with Pydantic after the SDK returns text.

Each call has a configured deadline (default 20s), 2048 output-token limit, bounded JSON payload (24,000 characters), one SDK attempt and no automatic retry. Malformed/empty/extra-field output, provider rate limit/unavailability, timeout and cancellation are handled without returning raw provider exceptions. Timeout explicitly means token consumption is unknown.

## 6. Actual model/configuration choices

No model ID is hardcoded. Backend settings: GEMINI_API_KEY; ADORA_GEMINI_FAST_MODEL; ADORA_GEMINI_PLANNER_MODEL; ADORA_GEMINI_ENABLED (default false); ADORA_ATELIER_SYNTHETIC_INPUTS_ONLY (default false); timeout and project-call cap. Existing root/service dotenv loading remains unchanged and private values were not edited.

Official model documentation lists the proposed `gemini-3.5-flash-lite` and `gemini-3.8-flash` families, but this account's access, Free Tier entitlement, SDK/model structured-output compatibility and quotas were not verified by inference. Configure IDs explicitly after owner validation; no billing activation was attempted. [Official model catalog](https://ai.google.dev/gemini-api/docs/models), [structured-output guidance](https://ai.google.dev/gemini-api/docs/structured-output).

## 7. Session and ownership architecture

**Authenticated-only persistence**, explicitly allowed by the request's secure fallback. All five endpoints require existing active-user JWT authentication. Every session lookup includes principal user ID and unexpired session; another owner or an expired session receives the same 404. No user ID from a request/model authorizes access. Admin role does not bypass this ownership check.

Sessions expire after four hours. No guest token is issued and no guest endpoint exists; guest access is denied rather than approximated insecurely. Existing authentication refresh/rotation policies remain unchanged. Expiry bounds access, not physical data retention; retention/deletion policy is deferred.

## 8. Conversation state and provenance

The existing session preferences JSON stores typed confirmed/inferred maps, optimistic version, accepted facts and latest journey. Required travel facts are destination UUID, days, travelers, start date, budget, tier and pace; accessibility, intention and companions are optional. Model facts enter inferred only. Explicit structured user facts override inferred values; later model guesses cannot silently replace confirmed facts. Review exposes missing keys plus a deterministic next-question prompt. Generation requires explicit confirmation of all required facts.

User turns and deterministic assistant notices persist in sequence. Resume returns the latest 20 messages in order, not an unbounded transcript. The model receives no account identity or full history. Unsupported personal contact patterns are rejected for free-text inference; arbitrary personal-data anonymization is not claimed.

## 9. Endpoint inventory

| Method | Path | Behavior |
|---|---|---|
| POST | `/api/v1/atelier/sessions` | Create authenticated planning session, 201 |
| GET | `/api/v1/atelier/sessions/{id}` | Owner-only bounded resume |
| POST | `/api/v1/atelier/sessions/{id}/turns` | Confirm structured facts and/or infer from text |
| POST | `/api/v1/atelier/sessions/{id}/generate` | Ground, propose, validate, price and persist |
| POST | `/api/v1/atelier/sessions/{id}/refine` | Material change to an existing valid revision |

PE-00's separate preferences PATCH is folded into confirmed updates on turns/refine for this narrow API. No duplicate ownership/confirmation endpoint was added. No streaming or frontend transport wiring.

## 10. Contract examples

Illustrative request (UUID placeholder must be replaced by an eligible local record):

```json
{
  "expected_version": 0,
  "idempotency_key": "sample-generation-001",
  "confirmed": {
    "destination_id": "00000000-0000-0000-0000-000000000010",
    "days": 2,
    "travelers": 2,
    "start_date": "2026-12-01",
    "budget_vnd": 4000000,
    "tier": "balanced",
    "pace": "balanced"
  }
}
```

Response includes session_id/version/expires_at, confirmed/inferred/missing/next_question, bounded messages and optional journey. Journey contains revision_no, typed stops, deterministic cost, structured validation and change summary. It never returns credentials/system prompts. Existing error envelope contains a stable nested `details.code`, e.g. missing_preferences, confirmation_required, insufficient_catalog, infeasible_itinerary, stale_version, session_busy, idempotency_mismatch, ai_not_configured, ai_rate_limited, ai_invalid_output or quota_unavailable.

## 11. Catalog retrieval contract

Requires an active destination and active destination-scoped places with source-backed provenance, allowed authenticity tier and non-stale verification window. Limits candidates to 40 ordered IDs. Test-only sources are excluded outside test environment. Model context contains selected IDs and typed travel facts, not raw catalog descriptions, HTML, instructions or invented commercial details.

Trusted attributes feed intensity/accessibility/opening-hours/minimum-visit/group constraints; malformed typed attributes are excluded. Missing hours/access remain unknown. At commit, destination activity and candidate attributes/status/eligibility are checked again. No eligible records or pricing profile yields a truthful failure before generation. No real-world venue/hotel/transport dataset was collected.

Current retrieval does not implement rich category/tag ranking or geographic preselection; geodesic measurements are used for actual proposed adjacent legs. These are future retrieval enhancements, not falsely advertised search capabilities.

## 12. Generation and repair pipeline

Authenticate → owner/version/idempotency check → request quota → durable reservation → short candidate/profile read transaction → external proposal → schema validation → trusted cost calculation → PE-01 feasibility validation → at most one repair with the same allowlist and structured violations → atomic accepted-state persistence.

There is no database transaction/row lock around Gemini calls. Repairs cannot supply their own prices/destination/user/provenance/routing claims: ModelPlan only accepts stops. Invalid final results never become itinerary revisions. Extraction is a distinct fast-model operation; there are at most two planning calls plus one extraction for a request that contains free text. No unbounded retries/repair loops.

## 13. Deterministic integration

Uses the actual price() function, current destination/tier/version reference profile, integer VND and null-cost handling. Complete prices are illustrative assumptions, not offers. Explicit budget is enforced by validate_itinerary. Profile versions remain immutable. Spatial legs use the existing PostGIS geodesic adapter; no road times are invented. Unknown opening hours/spatial facts are warnings, not verified claims. Unknown prices cannot confirm an explicit budget.

The provider cannot submit money because response DTOs forbid extra fields. Model-selected place IDs are checked against the server candidate set. Real domain tests continue to cover ordering, duplicates, accessibility, unknown/closed hours, density and budget failures. No PE-01 arithmetic or validation rules were rewritten.

## 14. Refinement and revisions

Refine requires a prior journey and explicit expected version. Updated facts re-run retrieval, costing and validation; a no-material-change refinement is rejected. Each success appends an immutable snapshot and updates the owner-bound existing itinerary header/current revision and session active pointer in one transaction. Prior revisions are not overwritten. Day/activity detail remains in the versioned snapshot; normalized itinerary_items projection is deferred rather than filling unknown item costs with zero.

Two HTTP scenarios exercised separate synthetic destination IDs, different coordinates/rates, valid generation, exact idempotent replay and a shorter-duration refinement with a new revision and lower deterministic cost.

## 15. Rate limits, quota and privacy

Reuses atomic Redis counters: per-user/session 15 and per-IP 30 per configured auth window (default 60s). Project inference cap defaults to 20 calls per same window; each actual inference/repair consumes a slot. Redis waits are bounded to two seconds and fail closed. Forwarded IP headers are not blindly trusted. Call count plus fixed output/prompt limits bounds usage; this is not precise billing metering.

Live adapter requires explicit enabled flag, configured key/model, test environment and server-declared synthetic-only input scope. Generation additionally derives synthetic status from source records. Both switches default off. Operator declaration does not automatically anonymize user text: never enable it for actual users/production conversations. Contact-pattern screening is limited, and real-user Free Tier privacy readiness is deferred. No real user PII was sent in this phase.

Successful operations record model/prompt version, token counts and measured adapter latency where available in existing usage/audit tables, not raw prompts/responses. Missing usage remains NULL. No rate/price or consumed-token claim is fabricated. Failed/ambiguous operations retain failed/processing idempotency state; failed-provider token usage remains unknown, not zero. Detailed failure telemetry/retention policy needs further work.

## 16. Transaction and idempotency handling

Owner session row locks serialize reservation and version checks. Existing idempotency_requests stores operation/key/hash and durable processing/completed/failed status. Completed replay returns the exact stored response before consuming request or AI quota. Body mismatches and in-flight duplicates conflict. A session-wide processing check prevents parallel keys from fanning out provider calls. Quota rejection precedes new reservation persistence.

External work follows reservation commit. Final transaction rechecks version/ownership/expiry/catalog and atomically appends messages, header/snapshot, usage/audit and completed response. Cancellation triggers shielded best-effort failure marking. An uncertain completed commit is not overwritten as failed; unresolved processing is quarantined instead of automatically re-invoking inference. A process crash may leave the session blocked until explicit operational reconciliation or expiry; automatic lease reclamation is intentionally absent. Separate physical-connection stress/fault-injection tests remain a limitation.

## 17. Offline verification evidence

Final executed results:

| Check | Actual result |
|---|---|
| Ruff app/tests/scripts | PASS |
| Strict mypy app | PASS, 66 source files |
| Full pytest on attested PG18/PostGIS + isolated Redis | **357 passed, zero failures/skips, 11.16s** |
| New Atelier service/HTTP tests | 11 passed |
| New mocked provider tests | 9 passed |
| Existing regression cases | 337 passed |
| Schema audit | PASS: 30 tables, 272 columns, 8 critical composite FKs, 10 critical indexes, 0002 head |
| Alembic check | No new upgrade operations |
| OpenAPI generation | Existing `pnpm api:generate` succeeded |
| Generated API client build/typecheck | Both passed |
| Dependency audit tool | pip_audit not installed; no audit result claimed |

SDK tests cover valid/empty/invalid JSON, forbidden fields, timeout, 429, 503, cancellation, unknown usage and context cleanup. Actual nonexistent-model entitlement was not tested. Service tests cover ownership, stale versions, missing facts, inference precedence, bounded repair success/failure, replay, in-flight duplicate conflict and Redis unavailable. Two real HTTP journeys and authenticated rejection were tested. This is focused coverage, not an exhaustive claim about every security/fault scenario requested; PII screening, separate-connection crash recovery, broader injection fuzzing and actual device/frontend integration remain unverified.

Initial snapshot tests failed because Python-mode decoding of strict nested DTOs rejected JSONB UUID strings/arrays. Corrected persistence/replay decoding to JSON-mode validation; original PE-01 strict types remain intact. Initial style/type diagnostics were fixed, not suppressed.

Test runtime reused the explicit identity-verifying tmpfs/loopback/attestation workflow, with newly generated credentials and task-owned PG18/Redis on 16549/16550. All migrations were local. Sanitized logs are outside Git under `F:\Coding\Adora System Mega Project\pe01r-scratch-20261126\pe02-*.log`. The two task containers were removed and their credential state discarded; existing ADORA services/volumes were untouched. No historical evidence was regenerated.

## 18. Live smoke status

**LIVE GEMINI SMOKE: NOT EXECUTED.** No opt-in smoke script or live call was run. Default pytest mocks SDK/provider boundaries. A future separately enabled synthetic smoke must enforce explicit models/key, hard call count, fixed token budget and no accounts/cloud writes. Mock success does not demonstrate actual Gemini inference.

## 19. Supabase status

Last accepted cloud milestone remains PE-01D Gate A. Gate B approval/deployment is not evidenced. This phase performed **SUPABASE CLOUD WRITES: 0**, no cloud migration/test/data import and no DATABASE_URL switch. Cloud Redis is not provisioned, so production runtime readiness is not claimed.

## 20. Frontend readiness

Generated contracts compile and endpoints support a later adapter. The frontend remains its approved deterministic presentation. PE-03 must reconcile its preference-array/phase/client-only state with this confirmed/inferred/version API, authenticate calls, handle error codes/review/quotas and apply actual model/candidate acceptance results. It must not label existing scripted UI as live AI before that integration is proven.

## 21. Risks, deferred work and reproducible local procedure

Guest issuance/claiming, rich candidate ranking, normalized item projection, production privacy policy, transcript retention, processing-row reconciliation and full independent-connection fault testing are deferred. No booking/availability/provider-price claims, official dataset or paid infrastructure was introduced. Live inference, exact model entitlements and cloud deployment require separate verification.

To reproduce safely: provision fresh task-owned loopback PostGIS/Redis; independently verify their IDs/bindings; create an explicitly disposable adora_pe01_* DB and matching fresh process token/comment; set ordinary DATABASE_URL and Redis URL to those targets, ADORA_ENVIRONMENT=test and ADORA_GEMINI_ENABLED=false. Never use SUPABASE_DATABASE_URL for tests. From services/api:

```powershell
.venv/Scripts/python.exe -m alembic upgrade head
.venv/Scripts/python.exe -m ruff check app tests scripts
.venv/Scripts/python.exe -m mypy app
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe scripts/audit_schema.py
.venv/Scripts/python.exe -m alembic check
```

From repository root: `corepack pnpm@12.16.1 api:generate`, then `--filter @adora/api-client build` and `--filter @adora/api-client typecheck`. No default command calls Gemini. Do not run these database tests against Supabase.

## 22. Implementation checkpoint

**da957436ee14723f39097892c62bddf74245f0c9** — `feat(api): implement gemini-powered atelier planning services`.

Selective inventory excluded the owner ZIP, .env, frontend and database migrations. The credential scanner initially flagged inherited development placeholder matches in .env.example/config; post-commit verification confirmed both exact strings existed in the parent and were explicitly development placeholders. No new actual owner credential was introduced. This report is committed separately; actual final documentation SHA is returned in chat, without a fabricated self-referential hash or amend.

## 23. Final Git state and recommendation

Branch: `feature/adora-pe02-gemini-atelier-api`. Main/origin/main unchanged. Final tracked work is committed; remaining untracked path is protected `docs/reports/assets/unrestricted-creative.zip`. No push, merge, deployment or PE-03 work occurred.

Recommend owner review of this authenticated, synthetic-development vertical slice, followed by expanded fault/privacy review and an explicitly controlled live synthetic Gemini/model-entitlement check. It is not production end-to-end acceptance. No cloud Gate B authorization is inferred.

**ADORA PE-02 — BACKEND CONTRACTS VERIFIED / LIVE GEMINI VALIDATION PENDING**
