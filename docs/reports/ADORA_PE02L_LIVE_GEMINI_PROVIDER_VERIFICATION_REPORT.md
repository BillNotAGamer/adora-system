# ADORA PE-02L — Live provider verification

Status: **Approved smoke executed once; live provider verification failed.** Two provider invocations, two request reservations, no retries. Actual results in the execution addendum below supersede the preparation snapshot in sections 1–12. The earlier zero-call and approval-pending statements describe preparation only.

## 1. Git baseline

Branch `feature/adora-pe02-gemini-atelier-api`; HEAD `96ca2911f80f039034e85ef8868b5cee021aca71`. Initial tracked tree clean; protected owner archive `docs/reports/assets/unrestricted-creative.zip` untracked. Root AGENTS and PE-02 report/configuration/provider contracts inspected. No frontend, migration, database or deployment changes.

## 2. Configuration readiness

The existing Settings explicitly loads root then service dotenv paths; process variables take precedence. Root .env remains Git-ignored and unmodified. GEMINI_API_KEY is configured; no value or identifying fragment was printed. Current application environment is development; inference and synthetic-only flags are false. These remain unchanged. Installed google-genai: **1.75.0**.

## 3. Exact intended models

| Role | Configured model | Official documentation | Actual live test |
|---|---|---|---|
| FAST | gemini-3.5-flash-lite | Listed; structured output supported | Not executed |
| PLANNER | gemini-3.8-flash | Listed; structured output supported | Not executed |

[FAST reference](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite), [PLANNER reference](https://ai.google.dev/gemini-api/docs/models/gemini-3.8-flash). Documentation does not prove this key's entitlement, Free Tier quota or actual SDK/model compatibility.

## 4. Call budget and approval boundary

**Actual live calls: 0.** Proposed approval: exactly **two maximum** provider requests—one FAST, one PLANNER—sequential and independent; no retries, model substitutions or corrective calls. The owner's absolute phase ceiling remains four total; the unused two are not automatic authorization for additional attempts.

Each call preserves the current 20-second configured timeout, 2,048 output tokens and one SDK attempt. Maximum requested output across this proposed run is 4,096 tokens; actual billing/Free Tier eligibility is unverified. Input is fixed synthetic text/catalog plus existing schemas/system instructions, with no accounts, private histories or tourism records.

## 5. Authentication and entitlement

NOT VERIFIED. Credential presence only is confirmed; no authenticated API call or model listing was performed. No quota, entitlement or billing claim is made before approval.

## 6. Structured-output checks prepared

FAST: one Vietnamese synthetic request describing two adults, two days and an illustrative 4,000,000 VND budget; validate the existing Extraction contract and record whether these expected preferences match.

PLANNER: two fixed fictional candidate UUIDs; request a two-day stops-only proposal, validate ModelPlan, reject monetary/extra fields through existing DTOs, and separately record allowlist and day-coverage checks. Output schema/identity validity is not actual travel feasibility or full Atelier end-to-end verification.

## 7. Sanitized error evidence

No live errors observed. The minimal adapter change adds optional numeric http_status to AIError, preserving existing safe error codes. This enables 403/404/429/5xx reporting without logging provider messages, headers, URLs or keys. Unknown transport/schema failures must remain distinguished from proven HTTP entitlement failures; do not infer quota exhaustion from a generic exception.

## 8. Usage and latency

| Model | API result | Pydantic validity | Latency | Input/output tokens |
|---|---|---|---|---|
| FAST | Awaiting approval | Unknown | Not measured | Unknown |
| PLANNER | Awaiting approval | Unknown | Not measured | Unknown |

The runner records only sanitized status, configured model, elapsed/provider latency, available usage counts and boolean validation results. It stores neither raw outputs nor prompts. On missing usage/failure, consumption remains unknown.

## 9. Security and execution controls

New `services/api/scripts/smoke_gemini.py` is preparation-only by default. Live mode requires both `--approve-live` and process-only `ADORA_PE02L_LIVE_SMOKE=1`, plus a fresh external JSON ledger. Existing ledgers cannot be overwritten. Reservation is persisted before each provider invocation, including ambiguous failures. There are exactly two cases; SDK retries remain disabled.

Only after owner approval, the runner creates a scoped Settings copy for test/synthetic inference; it does not modify root .env, application configuration or existing guard logic. No app, account, database engine, migration, Redis or Supabase imports are needed. SDK logging is disabled in the standalone smoke process. Default pytest never enables live mode.

Prepared action, **NOT EXECUTED**:

```powershell
$env:ADORA_PE02L_LIVE_SMOKE='1'
services/api/.venv/Scripts/python.exe services/api/scripts/smoke_gemini.py --approve-live --output 'F:\Coding\Adora System Mega Project\pe02l-scratch\approved-run-1.json'
```

Never rerun against a different fresh ledger to evade the four-call total phase ceiling. The operator must account for all attempts and seek further approval before corrective work. No production inference, database write, deployment, merge or push is authorized.

## 10. Offline verification and limits

Targeted Ruff passed; mypy passed for provider and smoke script (two source files). Existing provider tests plus new smoke guard tests: **12 passed, 0 failed, 0 skipped in 0.07s**. Tested preparation-only behavior, missing opt-in rejection and existing-ledger preservation, alongside existing mocked provider success/error/cleanup cases. These are offline checks, not model inference.

Exact commands from services/api:

```powershell
.venv/Scripts/python.exe scripts/smoke_gemini.py
.venv/Scripts/python.exe -m ruff check scripts/smoke_gemini.py tests/test_gemini_smoke_guards.py app/modules/atelier/ai_provider.py
.venv/Scripts/python.exe -m mypy app/modules/atelier/ai_provider.py scripts/smoke_gemini.py
.venv/Scripts/python.exe -m pytest tests/test_atelier_provider.py tests/test_gemini_smoke_guards.py -q
```

## 11. Final preparation Git state

HEAD remains `96ca2911f80f039034e85ef8868b5cee021aca71`; no commit created during preparation. Expected changes: modified provider error metadata; new smoke script, smoke guard tests and this report. Protected ZIP remains untracked and untouched. Final live results and SHA/status will be updated only after an approved run.

## 12. Recommendation for PE-03

Await the owner's explicit two-request budget approval. Then run each model once and report independently, stopping after the planned cases even if one fails. Do not claim live provider verification or full travel-planning E2E until actual evidence exists. Frontend wiring, Supabase deployment and real-user inference remain outside this checkpoint.

**LIVE GEMINI SMOKE: NOT EXECUTED — OWNER APPROVAL REQUIRED.**

## Approved execution addendum — 2026-11-26

The Lead Developer explicitly approved one FAST and one PLANNER request, maximum two actual API requests total, with no retries/substitutions/reruns. The prepared runner was executed **once**, on the host outside the network-restricted sandbox, with its process-only opt-in switch and fresh external ledger. No other live Gemini command was executed. SDK attempts remained one per model; timeout 20s and maximum output 2,048 tokens per call were preserved.

| Measurement | FAST | PLANNER |
|---|---|---|
| Model | gemini-3.5-flash-lite | gemini-3.8-flash |
| Provider invocations | 1 | 1 |
| Actual observed HTTP status | **400** | **Unknown / not retained** |
| API inference success | No | Not established |
| Safe category | ai_unavailable | ai_invalid_output |
| Valid structured response | None obtained | None obtained |
| Pydantic result | No validated extraction | No validated proposal |
| End-to-end elapsed time | **584ms** | **293ms** |
| Provider latency / token usage | Unknown | Unknown |
| Entitlement/quota finding | Not established | Not established |

These are failed-attempt elapsed times, not successful inference latency. FAST HTTP 400 proves a rejected HTTP response, not valid credentials, entitlement, exhausted quota or an identified schema cause. PLANNER's adapter category can arise from local SDK/schema validation or response validation; no retained status/raw exception permits a definitive attribution. A completed PLANNER HTTP transmission is **not proven**. Thus the ledger records two reserved/attempted requests, while actual remote receipt can only be confirmed by the FAST response. Do not equate reservations with two successful or necessarily transmitted API calls. No replacement attempt was made to fill this evidence gap.

The configured SDK default transport was inspected as HTTPX (`aiohttp` absent). An async status-only response hook was added to the adapter to retain actual HTTP status on successful responses, and Usage carries this optional integer. HTTP API exceptions retain their numeric status; headers, URLs, bodies and keys are not logged. The existing ValueError/schema-error path does not retain the hook's status or provider usage, which limits diagnosis of the PLANNER attempt. No raw model output, prompt or provider error text was stored to work around this limitation.

Exact approved execution:

```powershell
$env:ADORA_PE02L_LIVE_SMOKE='1'
services/api/.venv/Scripts/python.exe services/api/scripts/smoke_gemini.py --approve-live --output 'F:\Coding\Adora System Mega Project\pe02l-scratch\approved-run-1.json'
```

The external ledger is preserved at that path with `reserved_calls: 2` and both sanitized result records. It was not overwritten by another run. Remaining authorized attempts: **0**. Even a local pre-send failure does not authorize another invocation under this approval.

Post-execution offline regressions: **12 passed, zero failures/skips**; targeted Ruff passed; mypy passed for provider and runner (two source files). HTTP-error metadata assertions were added for the mocked 429 and 503 cases. No database was required or contacted for these checks.

Scoped changes: provider numeric error/status diagnostics and optional Usage HTTP status; dedicated opt-in runner; three guard tests; strengthened existing mocked status assertions; this report. Root .env and default inference flags remain unchanged by this task. Application remains inference-disabled/development by default; only the isolated smoke Settings copy used test/synthetic flags. SUPABASE CLOUD WRITES: **0**. No frontend, migration, deployment, push or merge changes.

Git checkpoint: starting HEAD `96ca2911f80f039034e85ef8868b5cee021aca71`, branch `feature/adora-pe02-gemini-atelier-api`. Scoped implementation/report commit SHA is returned in the final chat handoff after commit; a committed report cannot embed its own resulting SHA. Final status is checked to contain only the untouched/untracked protected archive `docs/reports/assets/unrestricted-creative.zip`.

Recommendation: do not claim live AI readiness or begin live PE-03 wiring based on these results. Review SDK request/schema preparation and improve sanitized error-stage observability using offline fixtures first. Any further live diagnostic request requires a new explicit owner-approved budget. Provider-level success would still not prove grounded travel-planning E2E.

**ADORA PE-02L — LIVE VERIFICATION BLOCKED**
