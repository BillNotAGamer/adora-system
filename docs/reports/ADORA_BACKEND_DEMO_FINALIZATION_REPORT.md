# ADORA backend demo finalization

2026-11-29, Asia/Bangkok. **Internal backend demo COMPLETE within the reviewed reference-data and simulation scope.** National discovery contains **170 unique source-backed geographic references, five per accepted COD unit**. Three permitted synthetic Gemini intent calls succeeded. Supported pilot planning, customer identity/persistence, service checkout, isolated payment simulation and immutable Travel Pack downloads pass integrated local verification. This does not establish independently verified tourism operations, public redistribution permission or commercial/production readiness.

## 1. Actual baseline and preservation

Branch: `feature/adora-data01-travel-knowledge`. Starting HEAD: `76ccc82b100e0cebf114551a175f4c3693e1e5c2`, parent `4b6c1a50add766df8e4f21680ea45e35bd093a09`, subject `feat(demo): deliver nationwide smart travel experience`. All 37 committed paths matched the DEMO-05 allowlist. Initial status was solely the protected untracked owner archive. No missing DEMO-05 commit was invented or created.

Read root/web AGENTS.md, accepted DEMO-01–05 reports and current identity, planning, provider, commerce, payment, document and database-safety implementations. The existing Python Gemini SDK/provider, strict operational contracts and Next.js/FastAPI boundaries are reused. Installed Next.js route documentation and applicable verification/React guidance were consulted. No dependencies, locks, cloud runner, historical report or migration were rewritten.

Both accepted batches replay identically: `pilot-20261126-final-v1` and `coverage-20261126-final-v2`. All **11 policy hashes, 31 retained input hashes and 13 output hashes**, plus the retained PBF/COD physical checksums, verify against authoritative records. The 1,141/1,139 historical source/entity counts and 407 pilot activity references remain unchanged. No national PBF extraction or operational Catalog import occurred.

Protected archive SHA-256: `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`. It remains untracked, unstaged and unchanged. Root `.env` was not edited; runtime secrets are external and process-scoped.

## 2. National discovery: exact outcome and review scope

Added **155 R1 geographic references** to the accepted 15 entries, preserving every original entry field. There are **167 R1 and three pre-existing identity-only R2 discovery entries; zero R3**. New entries comprise **111 named natural/cultural features and 44 settlement exploration anchors**. Town/city references are geographic destinations, not invented attractions. Legacy settlement names are retained as source names, not assertions about current administrative status.

“Reviewed/verified” here is field-scoped: exact gazetteer row identity/name, WGS84 coordinate range, accepted feature code, unique COD reference-point interior with over 60m boundary clearance, license/provenance and explicit editorial tags. It is **not independent field verification, a popularity ranking, proof of access/operations or planning eligibility**. Every addition explicitly records `independent_entity_verification=false`, `planning_eligible=false`, internal-only status and public-publication-ineligible status. Point assignment does not establish an entire park/feature's exclusive provincial extent or cadastral accuracy.

### Source and reproducibility

Targeted official tourism/public-source inspection continued beyond the historical failed Wikidata query. One government-domain result explicitly described its records as illustrative demo content and was excluded. No access restriction was bypassed. A permitted geographic-data export supplied the missing named references; no mass website scraping or national PBF processing was used.

[GeoNames documents its country-specific export, WGS84 fields, CC BY 4.0 license and absence of accuracy/timeliness warranties](https://download.geonames.org/export/dump/readme.txt). Its [feature-code reference](https://www.geonames.org/export/codes.html) supplies original entity classifications. We retain attribution, source IDs, source modification dates, observation date, row hashes, geographic evidence and editorial uncertainty without copying descriptions or imagery. COD-derived classification separately retains CC BY 3.0 IGO attribution. GeoNames upstream provenance is not assumed independent of every other provider. Public/commercial mixed-source clearance remains unresolved.

Source: `https://download.geonames.org/export/dump/VN.zip`, observed 2026-11-29. HEAD advertised and GET retained **1,968,931 bytes**; uncompressed member **8,438,006 bytes / 67,170 rows**. Pre-transfer caps were 8 MiB compressed / 40 MiB member. Physical SHA-256: `b02cdd564f97ad0a72953d3c4928505345389672bb2df0fbfee0eb2a36ef4c32`. The full export stays outside Git. Only the 155 explicitly selected, reviewed IDs are incorporated; extraction does not automatically fill a quota from arbitrary rows.

`curate_discovery.py` is an offline, checksum-gated reproducer with an explicit ID allowlist. It pins the accepted 15-entry baseline, GeoNames snapshot and COD archive. `discovery-review.json` records per-entry canonical fingerprints; the runtime rejects changed coordinates/province/identity/eligibility. The original DEMO-05 discovery fixture is preserved in Git history and as an externally hashed baseline, not overwritten in historical batches. New fixture artifacts use UTF-8/LF.

Two reviewed coastal candidates were rejected without weakening the existing 60m policy: GeoNames `8595198` (Đồ Sơn reference point, 4.43m) and `8550203` (Độc Cước temple reference point, 54.95m). Explicit alternatives are Haiphong settlement `1581298` and Khe Chang lake `10372294`. All retained additions pass the unchanged COD adapter, including its documented derived An Giang repair/limitations. A cross-entry audit found no new unresolved identity pair: the two accepted H?i An historic houses 168.71m apart remain distinct; accent-folded C?n S?n pagoda / C?n S?n island are different feature types in different provinces, 1,232km apart. Source IDs, names and geography are retained rather than automatically merging either pair.

### Province-by-province coverage

| Accepted COD unit | Code | Reviewed geographic entries / target | Shortfall |
| --- | --- | ---: | ---: |
| Hà Nội | VN01 | 5 / 5 | 0 |
| Cao Bằng | VN04 | 5 / 5 | 0 |
| Tuyên Quang | VN08 | 5 / 5 | 0 |
| Điện Biên | VN11 | 5 / 5 | 0 |
| Lai Châu | VN12 | 5 / 5 | 0 |
| Sơn La | VN14 | 5 / 5 | 0 |
| Lào Cai | VN15 | 5 / 5 | 0 |
| Thái Nguyên | VN19 | 5 / 5 | 0 |
| Lạng Sơn | VN20 | 5 / 5 | 0 |
| Quảng Ninh | VN22 | 5 / 5 | 0 |
| Bắc Ninh | VN24 | 5 / 5 | 0 |
| Phú Thọ | VN25 | 5 / 5 | 0 |
| Hải Phòng | VN31 | 5 / 5 | 0 |
| Hưng Yên | VN33 | 5 / 5 | 0 |
| Ninh Bình | VN37 | 5 / 5 | 0 |
| Thanh Hóa | VN38 | 5 / 5 | 0 |
| Nghệ An | VN40 | 5 / 5 | 0 |
| Hà Tĩnh | VN42 | 5 / 5 | 0 |
| Quảng Trị | VN44 | 5 / 5 | 0 |
| Huế | VN46 | 5 / 5 | 0 |
| Đà Nẵng | VN48 | 5 / 5 | 0 |
| Quảng Ngãi | VN51 | 5 / 5 | 0 |
| Gia Lai | VN52 | 5 / 5 | 0 |
| Khánh Hòa | VN56 | 5 / 5 | 0 |
| Đắk Lắk | VN66 | 5 / 5 | 0 |
| Lâm Đồng | VN68 | 5 / 5 | 0 |
| Đồng Nai | VN75 | 5 / 5 | 0 |
| TP. Hồ Chí Minh | VN79 | 5 / 5 | 0 |
| Tây Ninh | VN80 | 5 / 5 | 0 |
| Đồng Tháp | VN82 | 5 / 5 | 0 |
| Vĩnh Long | VN86 | 5 / 5 | 0 |
| An Giang | VN91 | 5 / 5 | 0 |
| Cần Thơ | VN92 | 5 / 5 | 0 |
| Cà Mau | VN96 | 5 / 5 | 0 |

Shortfall: **0 source-backed geographic entries against the 170-entry discovery target**. Operational tourism facts remain unknown. Exactly five editorial references is not exhaustive provincial tourism coverage. The three existing pilot clusters alone support full itinerary composition; other entries are explicitly discovery-only and cannot become itinerary/booking inventory.

## 3. Live AI intent interpretation

New typed operation: `adora-intent-interpretation-v1`, using the existing configured **`gemini-3.5-flash-lite`** and installed Google SDK. [Google's official model documentation](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite) confirms the identifier and structured-output capability. Existing provider timeouts (20 seconds), 2,048 output-token ceiling, temperature zero and one-attempt/no-retry policy remain. No model substitution, model listing, new account, paid-plan change or PLANNER call occurred.

Payload consists only of structured `interests`, `days`, `pace`, `budget`, `party_size`, plus version/consent/synthetic markers. No destination IDs, source rows, descriptions, coordinates, precise location, account identity, journey IDs, URLs, notes or credentials are included in model content. SDK authentication uses the existing server-side development key without logging it. All live inputs were synthetic.

Output allows only supported intent/weight pairs, pace, comfort and a bounded explanation **enum**. Strict Pydantic validation rejects extra fields, prices, invented IDs, duplicate intents and malformed values; explicit pace remains authoritative. The backend alone resolves destinations, transport and itinerary constraints. Weighted intent results feed the existing deterministic recommendation engine; schedules remain backend-generated reference plans.

| Synthetic profile | HTTP | Schema/internal validation | Input/output tokens | Measured elapsed | Grounded downstream result |
| --- | ---: | --- | --- | ---: | --- |
| Hanoi culture | 200 | PASS | 123 / 28 | 5,959ms | 9 unique source-backed stops; complete reference capacity |
| Da Lat nature/relaxation | 200 | PASS | 126 / 49 | 1,540ms | 6 stops; complete reference capacity |
| Da Nang–Hoi An discovery/culture | 200 | PASS | 126 / 49 | 1,473ms | 8 stops; honest partial result |

**Exactly three reservations and three provider invocations; zero retries; zero unused calls.** The new external ledger is `intent-live-authorization-01.json`, with results alongside it. Historical PE-02 ledgers were not reused/reset. Reservations are exclusive-lock protected and fsynced before transmission, model-bound and atomically replaced; uncertain locks, pending files, exhausted or corrupted ledgers fail closed. Failures consume their reservation.

Elapsed values include provider work, schema validation and local downstream grounding/composition; separate provider-only timing was available transiently but not retained and is not invented. Total reported usage is 375 input / 126 output tokens. HTTP 200 demonstrates access for these calls, not unlimited entitlement, future quota or a billing guarantee. Sanitized evidence contains no raw prompts, keys or personal data.

The live model assigned 60/40 nature/relaxation and discovery/culture weights; local replay of those actual results changes recommendation scores relative to unweighted matching in two profiles. Hanoi's single 100-weight culture intent appropriately preserves its base score. All downstream IDs resolve to the unchanged eligible pilot pool, with no duplicates. This is **live-ai-assisted-intent**, not a fully model-generated itinerary or verified source-transmission approval for the older reference-planning operation.

### Consent and fallback

The UI offers an unchecked, explicit least-data consent checkbox. No consent means local interpretation without provider invocation. Disabled/missing configuration, exhausted budget, timeout, HTTP error or invalid output returns honestly labeled `deterministic-preview`. Survey edits clear stale assistance status. Enum-only inputs and output rendering prevent source/free-text instructions from entering this operation. Customer/source transmission gates for the older planner remain unchanged.

The packaged runtime defaults both general and intent inference to **false**, preserving root defaults. Browser acceptance intentionally verifies disabled-provider fallback; live provider verification is the separate bounded synthetic process followed by real backend grounding. No live-AI browser session or unlimited public inference is claimed. Any additional live calls require a new explicit owner budget; this task's budget is exhausted.

## 4. Planning, customer and financial compatibility

Existing interest ranking, origin-dependent modeled transport, duration/time recomposition, transport alternatives, excluded source IDs and honest unsupported routes remain covered. The 18 synthetic route templates and three pilot clusters are unchanged. Da Nang–Hoi An remains partial when transfer time prevents requested activity capacity. Other provinces offer geographic discovery only, with a visible explanation and disabled compose action; server-side rejection also applies.

Existing Argon2/JWT/HttpOnly-session/Origin controls, owner filters, revision conflicts, saved journeys, server-only illustrative 100,000 VND service fee, idempotent orders, simulated events and immutable documents are reused. No migration was added or modified. Simulated transport costs never increase the chargeable ADORA service fee. Reference geometry is not an entrance, geodesic grouping is not a road duration, and unknown hours/prices/availability remain unknown.

Actual browser acceptance covers anonymous planning, registration/login, preserved draft, save/reopen, checkout, `paid_demo`, Travel Pack download, returning login and cross-account denial. The inspected `browser-finalization` example is a **122,764-byte PDF** preserving Vietnamese Unicode and explicit `NOT VALID FOR TRAVEL` / `NOT A TAX INVOICE` disclosures; repeat download is byte-identical. Its SHA-256 is `eaeffd9715704fedacfdfa1c1bbe57466528c8dbef4a569a10a71e4191bb51e8`. Historical order/document snapshots are not regenerated from changed current data.

## 5. Reproducible local runtime

`services/api/scripts/local_demo.py` provides `prepare`, `start`, `check`, `stop`, usable from Windows PowerShell with project Python. It uses installed Docker images/dependencies/Chrome; no dependency or global-software installation. Fresh external run directory, four distinct free loopback ports, random isolated credentials, dedicated disposable name, matching database comment and owner-labelled containers are required. Root/ordinary environment files and Supabase configuration are untouched.

Preparation applies canonical Alembic base→`0005_travel_pack`, runs Alembic check/schema audit and builds Next.js. Source/fixture hashes are stored externally. The default workflow builds current source; `--use-existing-build` is only for an explicitly prebuilt current tree. No cloud target, reset, destructive replacement, seeder, `stamp`, `create_all` or automatic fallback exists. Payment is explicitly local/test enabled and remains protected by the existing attestation contract.

Startup verifies ownership, identifies actual listener PID/creation/command and launched-process ancestry rather than trusting the Windows .venv launcher. Stop refuses changed process identity, stops only verified owned workers/containers and retains databases/evidence; it never deletes volumes. Stop is local process termination, not a production HTTP-drain protocol. An incomplete setup is retained for owner inspection, not silently overwritten or adopted.

Actual accepted environment: fresh `runtime-02`, PostgreSQL 17.5/PostGIS retained image, Redis 7.4, loopback PostgreSQL/Redis **55446/56393**, FastAPI **8116**, Next.js **3121**. Schema audit: **34 tables / 317 columns / nine critical composite foreign keys / 12 critical indexes / `0005_travel_pack`**. Actual HTTP health and dependency readiness return 200. Local attestation, 170-entry discovery, grounded composition and BFF smoke pass. No production/shared database was contacted.

Owned stop→start→check passed. Counts stayed identical across restart: 12 synthetic users, seven sessions, seven orders, seven attempts and one purchased composition snapshot. These are isolated demo records, not production users. The final runtime is running at `http://127.0.0.1:3121/ai-planner?mode=smart`.

Fresh setup, from repository root (choose a **new**, absent run directory):

```powershell
$demoRun = 'F:\Coding\Adora System Mega Project\adora-data-workspace\backend-finalization-next-run'
.\services\api\.venv\Scripts\python.exe -B services/api/scripts/local_demo.py prepare --run $demoRun
.\services\api\.venv\Scripts\python.exe -B services/api/scripts/local_demo.py start --run $demoRun
.\services\api\.venv\Scripts\python.exe -B services/api/scripts/local_demo.py check --run $demoRun
# When finished:
.\services\api\.venv\Scripts\python.exe -B services/api/scripts/local_demo.py stop --run $demoRun
```

Prerequisites: existing project dependencies, Docker engine, retained `postgis/postgis:17-3.5` and `redis:7.4-alpine` images, installed Chrome, and the accepted external pilot batches. Existing supported bootstrap handles dependency setup; this script does not install or upgrade anything. Keep the external directory owner-controlled: its runtime/environment files contain local secrets and must never enter Git. Preserve it to retain demo accounts/orders/documents. A changed code/fixture identity requires a fresh run, never editing pins to bypass checks. Port conflict, unavailable engine/source/renderer or failed migration stops setup with private diagnostics; do not substitute a cloud URL. Email verification/recovery delivery is still local/development capability, not certified operational delivery.

The first setup exposed Windows CP1252 subprocess-output decoding of build output. It was corrected with explicit UTF-8 log decoding; failed `runtime-01` evidence was retained, its owner-labelled containers stopped and no volume deleted. The corrected fresh `runtime-02` completed normally. No success is claimed for the failed setup.

## 6. Actual verification

Evidence root: `adora-data-workspace/backend-finalization-20261129/`. Large logs, source ZIP, private settings, browser profiles/recordings, PDFs and screenshots remain outside Git.

| Gate | Result |
| --- | --- |
| Pre-live SDK/intent/guard tests | 43 passed, zero failed/skipped; `intent-offline-final.xml` |
| Expanded API/PostgreSQL regression | **454 passed, zero failed/errors/skips**, 36.14s; `api-final.xml` |
| Separate security/rate-limit/authorization | **12 passed**, 2.39s; `security.xml` |
| Accepted travel-data regressions | **112 passed**, 40.95s; `data.xml`; no real-source extraction |
| Web units | **67 passed**, zero failures/skips |
| New complete product browser | **34 assertions passed**; `browser-final-bytes/results.json` |
| Existing DEMO-01–04 browser | **25 / 26 / 25 / 32 assertions passed** |
| Cinematic CXP | PASS; keyboard/history/mobile/reduced motion/no-JS/eight widths; recordings decode |
| TypeScript/OpenAPI/client | PASS; generated client and web typecheck |
| ESLint | PASS; same 16 inherited image warnings in unchanged creative-lab files |
| Ruff / format | PASS; app/tests plus new tooling lint, changed Python formatting |
| Strict mypy | PASS; 90 app/test files with API config; explicit 93-file combined check includes new tools |
| Next.js production build | PASS, including fresh startup workflow and final UI build |
| Alembic/schema | PASS; no new upgrade operations; existing head/audit |
| Historical replay/integrity | Both batches `replay_identical`; physical input/output/policy hashes match |
| Real provider | Three HTTP 200 responses; structured/internal validation and local grounding PASS |
| Runtime restart | PASS; owned identities and persistent counts retained |

The explicit tools typing check combines the unchanged API strict configuration with the existing travel-data project's Shapely missing-stub boundary; no strict application checks or dependencies were weakened. Initial attempts to analyze the spatial adapter under only API settings reported absent library stubs; the established spatial-library configuration resolves that tooling mismatch.

An initial expanded API run had 453 passes and one expected-origin configuration failure: the unchanged identity test requires established `localhost:3000`, while the new runtime serves `127.0.0.1:3121`. The final **test process only** supplies the established local origins; actual runtime Origin enforcement remains restricted to its configured web origin. The rerun passes all 454 tests. The earlier failed XML/log remains retained. Historical test assertions were not removed or skipped; catalog/UI expected coverage assertions were updated from 15/170 to the new 170/170 target and supplemented with discovery-only/tamper/baseline preservation tests.

Visual review inspected mobile 390px, tablet 768px and desktop 1440px screenshots. Browser overflow checks pass 360/390/768/1024/1440/1920. The accepted paper/ink palette, focus/header spacing, cinematic navigation and simulation disclosures remain. No physical-device, screen-reader, public deployment or operational feasibility certification is claimed.

## 7. Exact changes, closure and remaining boundaries

Exactly **20 reviewed source/test/data/report paths**:

```text
apps/web/src/app/api/smart-travel/route.ts
apps/web/src/components/planner/smart-travel-panel.tsx
apps/web/src/lib/smart-travel.test.ts
apps/web/src/lib/smart-travel.ts
data/demo05/discovery-review.json
data/demo05/discovery.json
docs/reports/ADORA_BACKEND_DEMO_FINALIZATION_REPORT.md
packages/api-client/src/schema.d.ts
scripts/verify_demo05.mjs
services/api/app/core/config.py
services/api/app/modules/atelier/ai_provider.py
services/api/app/modules/atelier/provider_schema.py
services/api/app/modules/demo_planning/intent.py
services/api/app/modules/demo_planning/intent_schemas.py
services/api/app/modules/demo_planning/smart.py
services/api/scripts/curate_discovery.py
services/api/scripts/local_demo.py
services/api/scripts/smoke_intent.py
services/api/tests/test_backend_finalization.py
services/api/tests/test_demo05.py
```

One authorized local commit subject: `feat(demo): finalize nationwide data and backend demo`, parent `76ccc82b100e0cebf114551a175f4c3693e1e5c2`. The actual resulting SHA and exact committed list are returned in the owner-facing handoff and external `final-git-state.json`; a report cannot contain the hash of its own commit. Closure requires reviewed explicit paths, byte-identical UTF-8/LF Git blobs, clean staged whitespace, unchanged policies/migrations/archive and no unrelated files.

Remaining public/production decisions: independent operational enrichment, source-specific publication/commercial review and attribution, verified hours/access/entrances, real supplier inventory, approved commercial prices/tax policy, operational email recovery, production runtime/security review and any future real payment gateway. Nationwide discovery does not authorize nationwide extraction, planning outside the three clusters, R2/R3 promotion, bookings or public data publication. Additional live AI calls need a fresh owner decision; no old ledger is reset.

Production/shared database operations **0**; Gemini calls **3 synthetic intent-only calls**; real payment/supplier calls **0**; national PBF extractions **0**; operational imports **0**; migrations added/changed **0**; deployment/push/merge **0**. Authorized local database setup/test/customer/simulation/cache writes and bounded public-source discovery did occur and are not represented as zero activity.

No DEMO-06 or new routine phase was started. Final technical verdict: **ADORA BACKEND DEMO — COMPLETE**, scoped to the internal, geographic-reference, backend-planned and simulated-commercial demo described above.
