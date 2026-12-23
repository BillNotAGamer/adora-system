# ADORA PE-02L-R2 — Controlled live provider reverification

Date: 2026-11-26, Asia/Bangkok. **Live FAST basic inference, FAST structured extraction and PLANNER structured proposal verified.** This is provider-level synthetic verification, not full Atelier planning E2E acceptance.

## 1. Git and authorization baseline

Branch: `feature/adora-pe02-gemini-atelier-api`. Starting HEAD: **750029c48c52b699ee9096d2287386de1fc3edda**. Initial tracked tree clean; protected `docs/reports/assets/unrestricted-creative.zip` remained untracked. Read root AGENTS, R1 remediation report, provider/transfer schema and smoke safeguards. Accepted PE-02/R1 history is preserved; no push, merge or deployment.

The owner explicitly granted a **new maximum of three invocations**: FAST basic; FAST structured only after basic succeeds and offline checks pass; PLANNER independently. No retries, substitutions, model-listing calls or extra live diagnostics were authorized or performed.

## 2. Mandatory offline preflight

Existing SDK remains google-genai **1.75.0**. The repaired PLANNER transfer schema passed real-SDK serialization through HTTPX MockTransport. Added a minimal FAST transfer schema using that SDK's public types.Schema fields: object/properties, nullable scalars, string enums and inclusive numeric bounds. It avoids Pydantic-specific defaults, references, UUID/date formats and additionalProperties metadata on the provider wire. This is a bounded provider-facing representation, not a rewrite of core contracts.

Strict internal Extraction/Preferences/ModelPlan remain unchanged. UUID/date validation, extra-field rejection, integer ranges, monetary restrictions, candidate allowlists and deterministic business validation remain authoritative after inference. FAST transfer coverage is checked against the internal preference field set. This R2-authorized alternative does not retroactively prove the precise cause of historical HTTP 400.

Before live execution: Ruff passed; strict mypy passed across app plus R2 runner (68 source files); **34 offline tests passed, zero failures/skips**. Tests cover actual SDK request serialization with sockets blocked, repaired schemas, mocked statuses/invalid output, smoke guards, R2 conditional ordering, three-call cap/accounting and schema-free basic generation. No live request occurred during preflight.

## 3. Isolated R2 runner and ledger

New `services/api/scripts/smoke_gemini_r2.py` requires `--approve-r2`, process-only `ADORA_PE02L_R2=1`, exact approved configured model IDs, backend key presence and a fresh external ledger. No production flags are changed. It constructs only a scoped test/synthetic Settings copy and uses fixed synthetic inputs.

Each attempt is reserved before invocation; JSON ledger is flushed and fsynced before the call. Maximum reservations: three. Existing ledgers are refused. FAST structured is skipped if basic fails; PLANNER still runs independently if safe. SDK attempts remain one, with no automatic retries. Timeout 20 seconds and output maximum 2048 tokens per invocation remain unchanged. No schema/MIME constraint is sent for FAST basic.

Executed exactly once:

```powershell
$env:ADORA_PE02L_R2='1'
services/api/.venv/Scripts/python.exe services/api/scripts/smoke_gemini_r2.py --approve-r2 --output 'F:\Coding\Adora System Mega Project\pe02l-scratch\r2-approved-run-20261126.json'
```

External R2 ledger: `F:\Coding\Adora System Mega Project\pe02l-scratch\r2-approved-run-20261126.json`.
SHA-256: **fb0a4442c845756ddaca231f9c5614569125153913f9d876691035761d11c672**.
It contains three reserved, completed records; all three received HTTP responses. No raw generated text, provider body, prompt, header or credential is stored there.

## 4. Actual live results

| Measurement | 1 — FAST basic | 2 — FAST structured | 3 — PLANNER structured |
|---|---|---|---|
| Model | gemini-3.5-flash-lite | gemini-3.5-flash-lite | gemini-3.8-flash |
| HTTP transmission established | Yes, response observed | Yes, response observed | Yes, response observed |
| Actual HTTP status | **200** | **200** | **200** |
| Inference result | Nonempty text returned | Structured extraction returned | Structured stops returned |
| Recorded stage | response_decoding | pydantic_validation | pydantic_validation |
| Client elapsed time | **2026ms** | **2146ms** | **6105ms** |
| Input/prompt tokens | **23** | **124** | **311** |
| Output/candidate tokens | **27** | **108** | **125** |
| Internal validation | Not applicable to plain text | **Extraction passed** | **ModelPlan passed** |
| Additional checks | No structured-compatibility claim from basic alone | Expected days=2, travelers=2, budget=4,000,000 all matched | Only supplied fictional UUIDs; days {1,2} covered |
| Failure category | None; success | None; success | None; success |
| Model access established | Basic access, at this time | Structured extraction access, at this time | Structured proposal access, at this time |

Elapsed figures include SDK preparation, HTTP, decoding and cleanup; they are not isolated model compute latency or performance guarantees. Token figures are the SDK's available prompt/candidate counts, not a billing total or evidence about hidden reasoning tokens. No price, plan entitlement or future quota limit was inferred from them.

FAST structured success is independent evidence beyond plain-text success. Both structured outputs were revalidated through unchanged internal DTOs. The PLANNER allowlist check was explicit; extra/monetary fields would fail ModelPlan's forbidden-extra rule. FAST's `allowlist_valid` ledger field is a generic vacuous success flag and is not evidence of catalog selection; only PLANNER performed that check.

## 5. Prior versus new budgets

| Approval/workstream | Budget/accounting | Outcome |
|---|---|---|
| Historical PE-02L approval | Two reserved attempts; no retries; still consumed, never reset | FAST HTTP 400; PLANNER invalid-output category, transmission unproven |
| R1 remediation | Zero authorized/executed live calls | Offline-only schema/diagnostic repair |
| New R2 approval | At most 3; **3 invoked, 3 observed HTTP 200; 0 unused** | All approved cases passed |

Historical ledger remains unchanged: `F:\Coding\Adora System Mega Project\pe02l-scratch\approved-run-1.json`, SHA-256 **8067137d035e3d092572ab82e30e2f6122114f2dfe18418ee5b0d92712fadc38** before and after R2. No unused historical phase budget was reused. No further request is authorized by this result.

## 6. Post-run offline verification

Repeated after the bounded live process terminated:

```powershell
# From services/api; no live opt-in switch in these commands:
.venv/Scripts/python.exe -m ruff check app tests scripts
.venv/Scripts/python.exe -m mypy app scripts/smoke_gemini_r2.py
.venv/Scripts/python.exe -m pytest tests/test_gemini_r2.py tests/test_gemini_serialization.py tests/test_atelier_provider.py tests/test_gemini_smoke_guards.py -q
```

**34 passed, zero failures/skips in 6.43s**; Ruff passed; mypy passed (68 source files). Breakdown: R2 tests 4, serialization/stage cases 18, provider mocks 9, original smoke guards 3. Offline cases use dummy credentials and mocks, not live API calls.

No broader database campaign was rerun: this checkpoint forbids database writes, and the changed surface is provider schema/smoke tooling. R1's 378-test campaign is historical evidence, not claimed as a new R2 result. No database containers or migrations were started here.

## 7. Security and scope preservation

Root .env remained unchanged and ignored. Application defaults were checked after execution: Gemini enabled=false, synthetic-only=false, environment=development. Only the standalone process used scoped test flags. No real accounts, traveler identity, conversation history, tourism catalog, booking facts or provider prices were sent. The two UUID candidates were fictional and neither fetched from nor written to any database.

SDK logging was disabled inside the standalone process. Only safe status, model ID, stages, booleans, timings and available usage were recorded. API keys, sensitive URLs, headers and raw model/provider bodies were not logged. **Supabase and other database writes: 0.** No frontend, API contract, billing, dependency, migration, deployment, merge or push changes occurred. The owner archive was not modified/staged.

## 8. Remaining uncertainties and recommendation

These responses establish usable model access and compatible synthetic structured inference at the time of testing. They do not prove Free Tier billing classification, durable quota availability, future model behavior, production PII suitability, database-grounded generation, pricing/feasibility correctness for this particular model output, repair behavior with live inference, or frontend integration. No deterministic itinerary-feasibility run or full Atelier API E2E test is claimed for this provider-only experiment.

The historical FAST HTTP 400's exact cause remains unconfirmed. R2 demonstrates success with the minimal transfer schema and current conditions; it does not retroactively identify Google's earlier rejection reason. No additional diagnostic request was made.

Recommend owner review of provider evidence and planning a separately scoped integration checkpoint. Do not automatically start PE-03, live user traffic, cloud schema deployment or further inference. Real-user privacy/cost controls and the separately gated Supabase deployment remain independent decisions.

## 9. Exact changes and implementation commit

Implementation: **decf899310088de665edb512b3d1b1fb1156447c**, `test(api): verify bounded R2 live inference with compatible FAST schema`.

```text
services/api/app/modules/atelier/provider_schema.py
services/api/scripts/smoke_gemini_r2.py
services/api/tests/test_gemini_r2.py
services/api/tests/test_gemini_serialization.py
```

Separate documentation commit adds this report only. Final full documentation HEAD is returned in chat after commit; no self-referential SHA is fabricated. Historical reports and ledgers are preserved.

## 10. Final Git state

Branch remains `feature/adora-pe02-gemini-atelier-api`. Main and origin/main remain **3a28b222345679445f878c182b265e0234f574e0**. After the report commit, tracked work is committed; exact remaining status is checked to be:

```text
?? docs/reports/assets/unrestricted-creative.zip
```

**ADORA PE-02L-R2 — LIVE FAST AND PLANNER VERIFIED**
