# ADORA PE-02L-R1 — Offline Gemini compatibility remediation

Date: 2026-11-26 (Asia/Bangkok). **No live Gemini requests, model-listing calls or connectivity probes were made. Remaining authorized live budget: ZERO.**

## 1. Git baseline

Branch `feature/adora-pe02-gemini-atelier-api`; initial HEAD **60957f2929b815efd4af9a7b7cc5b10fd00b4db2**. Initial tracked tree clean; only owner-owned `docs/reports/assets/unrestricted-creative.zip` untracked. Read root AGENTS, the complete PE-02L report including its approved execution addendum, provider, contracts, smoke runner, configuration, installed SDK implementation and existing tests. No service-subtree AGENTS applies.

No frontend, database schema, dependency/lockfile, environment secret or historical report change was made. Main/origin/main, previous commits and owner archive are preserved. No merge/push/deployment.

## 2. Offline request/schema reconstruction

Installed SDK remains **google-genai 1.75.0**. Configured FAST and PLANNER remain `gemini-3.5-flash-lite` / `gemini-3.8-flash`. No account entitlement verification was attempted.

The fixed smoke cases were extracted into a pure `smoke_cases(settings)` function without changing their inputs. Tests call the **real installed SDK**, using a dummy key, an injected HTTPX MockTransport and a socket-connect rejection guard. Captured request JSON is inspected only in memory. Tests verify the original synthetic contents, existing system instruction, exact model path, JSON response MIME type, temperature zero and output cap 2048. No prompts/headers/credentials/raw response bodies are saved as evidence.

Historical schema inspection/reconstruction found:

| Path or construct | Installed-SDK result |
|---|---|
| FAST root/nested Preferences `additionalProperties:false` | Conversion succeeds; serialized `additional_properties:false` remains |
| FAST optional fields `anyOf` with null / default null | Converted to nullable typed fields; null defaults omitted |
| FAST nested `$defs` / `$ref` | Inlined before mock dispatch |
| FAST tier/pace enum and numeric bounds | Retained in converted request |
| FAST UUID/date formats and string bounds | Serialized; actual server acceptance remains unknown |
| PLANNER `$defs.Stop.properties.start_minute.exclusiveMaximum` | SDK Schema validation rejects this keyword before HTTP dispatch |
| PLANNER `$defs.Stop.properties.end_minute.exclusiveMinimum` | Same pre-dispatch rejection |

Historical PLANNER reconstruction raises **Pydantic ValidationError inside SDK schema preparation**, with zero mock HTTP dispatches. A regression asserts field paths containing exclusiveMaximum/exclusiveMinimum without persisting raw exception text. Historical FAST serializes and reaches MockTransport; its HTTP 400 is not reproduced or explained by a local converter exception.

## 3. Confirmed defects versus hypotheses

**Confirmed:** passing the original ModelPlan class directly as response_schema is incompatible with SDK 1.75.0's Schema representation of the two exclusive-bound keywords. The broad prior catch mislabeled this pre-send failure as invalid model output. This is a demonstrated defect and a plausible explanation for the historical PLANNER attempt, whose actual transmission was not proven.

**Unconfirmed:** the precise historical FAST HTTP 400 cause. No Google response details were retained; offline success cannot prove that the remote model accepts the serialized schema, request configuration or account. additionalProperties, formats or other service-side restrictions are possible investigation areas, not established causes. The FAST schema is therefore deliberately unchanged. Do not interpret this work as fixing the historical FAST HTTP rejection.

## 4. Exact corrective changes

Added a small provider-facing **PLANNER/repair transfer schema**, built with public SDK types.Schema. It contains exactly stops/place_id/day/start_minute/end_minute, required-field declarations and bounded array/integer limits. The exclusive integer bounds become equivalent inclusive bounds: start 0..1439; end 1..1440; day 1..7; stop count 1..49. No broad regex or arbitrary schema rewriting.

Provider-facing place_id is a string; strict UUID decoding remains in unchanged internal Stop/ModelPlan validation. Provider-only schema does not carry additionalProperties:false; internal `extra=forbid` still rejects unknown fields and monetary additions. Backend allowlist, costing and feasibility rules are untouched. Revalidation rejects empty stops, extra prices, malformed UUIDs and start_minute=1440 after a mocked HTTP 200.

FAST continues to use the original Extraction contract directly. No dependency upgrade, new model ID or billing/network setting was introduced. This intentionally limits the repair to demonstrated incompatibility rather than guessing a FAST fix.

## 5. Safe error-stage observability

AIError retains safe code and optional numeric HTTP status, adding stage and exception class only. No error message/body/header/URL is exposed. Smoke results now include these safe diagnostics.

| Observed boundary | Recorded stage / outcome |
|---|---|
| Configuration/operation rejection | request_configuration |
| SDK preparation before request hook | schema_conversion_or_serialization / ai_request_invalid |
| Request hook, before response | transport; HTTP status remains unknown |
| HTTP 400/401/403/404/429/503 | http_response, actual observed status, distinct safe category |
| Malformed HTTP response envelope after 200 | response_decoding, status 200 retained |
| Parsed SDK text rejected by internal DTO | pydantic_validation / ai_invalid_output, status 200 retained |

Conversion and serialization share a boundary because the public SDK performs both within generate_content; the adapter does not pretend it can distinguish their exact internal instruction. The dedicated legacy-schema test independently establishes that this particular failure is conversion. HTTP 400 now maps to ai_request_rejected, not generic service unavailability. 401/403/404 map to authentication/access/model categories; these do not prove a historical entitlement diagnosis. Existing endpoint response shapes remain unchanged; the new diagnostics are internal/smoke metadata.

Cancellation propagates and async-client cleanup remains context-managed. Existing timeout handling and no-retry policy remain. No successful HTTP status is invented when no response hook ran.

## 6. Verification results

| Executed check | Result |
|---|---|
| Ruff `app tests scripts` | PASS |
| Strict mypy `app scripts/smoke_gemini.py` | PASS, 68 source files |
| Provider + smoke guards + real-SDK serialization tests | **30 passed, zero failures/skips**, 6.49s |
| Broader full pytest on fresh attested disposable PostGIS/Redis | **378 passed, zero failures/skips**, 23.35s |

The 18 new serialization/boundary cases cover both exact fixed smoke requests, historical pre-dispatch failure, six HTTP error statuses (400/401/403/404/429/503), successful structured responses and real SDK usage parsing, five invalid output cases, response-envelope decoding, transfer/internal boundaries, pre-transport stage and transport status uncertainty. Existing provider tests cover timeout/cancellation/cleanup/unknown usage; smoke guard tests cover missing approval and immutable prior-ledger behavior.

Actual SDK tests use in-memory MockTransport and reject socket connections. No model listings or network mocks that silently fall through to Google are used. Broader tests use existing fake providers and a newly created tmpfs-backed loopback PG18/Redis target with container-identity verification and fresh attestation. Canonical migrations were applied only there; no cloud connection was made. Both task containers were removed after results were recorded, with no volume deletion; generated local credential state was discarded. Existing services remain untouched.

Commands from services/api:

```powershell
.venv/Scripts/python.exe -m ruff check app tests scripts
.venv/Scripts/python.exe -m mypy app scripts/smoke_gemini.py
.venv/Scripts/python.exe -m pytest tests/test_gemini_serialization.py tests/test_atelier_provider.py tests/test_gemini_smoke_guards.py -q
# With process environment set only to the verified disposable local target:
.venv/Scripts/python.exe -m pytest -q
```

Sanitized broader log: `F:\Coding\Adora System Mega Project\pe01r-scratch-20261126\pe02l-r1-regression.log`. Local cleanup evidence: `F:\Coding\Adora System Mega Project\pe02l-scratch\r1-cleanup.json`. No raw model payload was exported.

## 7. SDK/model configuration and safety

SDK 1.75.0 and model IDs remain unchanged. Configured application defaults were checked: Gemini enabled=false, synthetic-only=false, environment=development. Root .env was not modified, disclosed or staged. The HTTP timeout and 2048-token output limit remain unchanged. No production inference, frontend code, generated API contract, live AI endpoint, Supabase write/migration, push or deployment was introduced.

## 8. Historical live accounting

Previous approval reserved **two attempts**: FAST HTTP 400, PLANNER ai_invalid_output with unknown HTTP status. Neither produced valid output. These historical facts and unknown token usage remain unchanged. New live requests in R1: **0**. Remaining authorization: **0**, irrespective of unused historical four-call ceiling or evidence that PLANNER could fail before transmission.

Historical external ledger remains byte-for-byte unchanged:
`F:\Coding\Adora System Mega Project\pe02l-scratch\approved-run-1.json`.
SHA-256 before/after: **8067137d035e3d092572ab82e30e2f6122114f2dfe18418ee5b0d92712fadc38**.
No new live ledger was created. Smoke's default path remains preparation-only; existing-ledger refusal and explicit flag/process-switch requirements remain intact. No executable approval is inferred from this remediation request.

## 9. Remaining unknowns

FAST's actual HTTP 400 cause, key/model entitlement, quotas, real provider inference, remote acceptance of the PLANNER transfer schema and actual token/latency behavior remain unverified. Offline HTTP 200 responses are authored fixtures, not real Gemini results. Offline serialization compatibility is not server-side compatibility or travel-planning E2E success. No actual request/body reproduction was sent to Google.

## 10. Changed files and commits

Implementation **037ca3e28a22136811dbb0bc952890e684f37232**, `fix(api): adapt planner schema for Gemini SDK and classify provider stages`:

```text
services/api/app/modules/atelier/ai_provider.py
services/api/app/modules/atelier/provider_schema.py
services/api/scripts/smoke_gemini.py
services/api/tests/test_gemini_serialization.py
```

Separate documentation commit adds this report only. The actual full final documentation HEAD is returned in chat after commit; no self-referential SHA is invented. Final branch remains feature/adora-pe02-gemini-atelier-api; main/origin/main remain unchanged. Final remaining status is checked to be only `?? docs/reports/assets/unrestricted-creative.zip`.

## 11. Recommendation and stop

Review the confirmed PLANNER repair and stage evidence first. If the owner wants another live experiment, obtain an entirely new explicit budget and manifest naming models, payloads, call count and sanitized stage/status capture. Do not automatically replay the historical ledger, use leftover phase budget, change models or weaken internal validation. FAST needs further owner-reviewed diagnostic evidence before any claim of repair. No new live call is requested or executed as part of R1.

**ADORA PE-02L-R1 — OFFLINE DIAGNOSTICS COMPLETE / ROOT CAUSE UNCONFIRMED**
