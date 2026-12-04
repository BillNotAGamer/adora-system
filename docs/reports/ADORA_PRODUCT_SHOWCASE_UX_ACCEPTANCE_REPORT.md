# ADORA Product Showcase & UX Acceptance

29 November 2026. Verdict: **ADORA PRODUCT SHOWCASE — INTERNAL DEMO READY** for the tested isolated internal environment. This is not public deployment, commercial, operational travel-feasibility or accessibility certification.

## Baseline and preservation

Branch: `feature/adora-data01-travel-knowledge`. Starting HEAD: `dde0c9a6f147cd78fa5f9efbba7f811941498214`, subject `feat(demo): finalize nationwide data and backend demo`, parent `76ccc82b100e0cebf114551a175f4c3693e1e5c2`. The Backend Finalization closure already existed. Its exact 20 paths and blob bytes were checked against the retained final Git evidence; no additional closure commit was necessary.

Initial status contained only `?? docs/reports/assets/unrestricted-creative.zip`. Its accepted SHA-256 is `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`. It remains unchanged, untracked and unstaged. Applicable root/web instructions and the existing verification/React review guidance were applied. No new framework or dependency was installed.

All 11 accepted byte-sensitive travel-data policies match their recorded hashes and committed blobs. Both historical batches replay identically; final-v2 remains 1,141 source records / 1,139 entities, including 407 eligible pilot activity references. All existing `data/demo05` fixtures and historical SQL/Alembic artifacts remain byte-identical. Root environment configuration was not changed. `baseline.json`, `preservation.json` and the final Git evidence are external to Git.

Nine inherited DATA-01 aggregate JSON working files use CRLF while their Git blobs use LF. Their physical and Git digests remain distinct and are recorded in `inherited-text-representations.json`; no bytes were normalized or staged. In particular, the retained final-v2 manifest still has its authoritative physical SHA-256 `fa7551ff3044a8d755aeaf17eb1f103baacfb7581e10dc6cff42b9db31286159`. Historical replay checks the accepted physical artifacts; staged blob equality applies to the thirteen reviewed showcase files.

## Verified runtime

Reused the owner-controlled, identity-checked disposable runtime under `adora-data-workspace/backend-finalization-20261129/runtime-02`. The accepted `services/api/scripts/local_demo.py` workflow verified container ownership, database attestation, source fixtures and local service health. No account, order, volume or retained evidence was reset or deleted.

PostgreSQL 17.5 and Redis use loopback ports 55446 and 56393; FastAPI uses 8116 and production Next.js uses 3121. Schema audit: **34 tables, 317 columns, 9 critical composite foreign keys, 12 critical indexes, revision `0005_travel_pack`**. Alembic check found no new operations. No migration was introduced or applied during this task.

The final production build ID is `eaXlfJKbN04CrxghB8eVD`. The accepted runtime was safely stopped, rebuilt and restarted to load the reviewed source changes. Health checks and actual browser-to-BFF-to-FastAPI-to-PostgreSQL flows passed. No Supabase/shared database was contacted.

Existing PowerShell workflow, from repository root:

```powershell
$demoRun = 'F:\Coding\Adora System Mega Project\adora-data-workspace\backend-finalization-20261129\runtime-02'
.\services\api\.venv\Scripts\python.exe -B services/api/scripts/local_demo.py check --run $demoRun
# The identity-checked workflow also supports start/stop; stop never deletes volumes.
.\services\api\.venv\Scripts\python.exe -B services/api/scripts/local_demo.py stop --run $demoRun
.\services\api\.venv\Scripts\python.exe -B services/api/scripts/local_demo.py start --run $demoRun
```

Private runtime files stay outside Git and outside the review package. The internal entry point is `http://127.0.0.1:3121/ai-planner?mode=smart` while this local runtime is running.

## Actual visual findings and targeted changes

The initial production walkthrough passed 34 functional assertions but revealed substantial navigation friction. Rendering all 170 national references in the primary flow produced a 37,214px Hanoi document at 390px width. Recommendation cards exposed engineering score/reason text; mobile survey selects had insufficient width; static progress labels and a collapsed account section made continuation awkward. Account/checkout copy predated the existing simulator. PDF itinerary headings exposed internal area keys.

The refinements preserve the cinematic homepage, original Atelier, paper/ink/gold system, fonts, animation and all backend ownership/financial rules:

- The national library is a native collapsed disclosure with nine entries per page, explicit totals, previous/next controls and all 34 filters. Recommendations remain directly available. No source entry was removed.
- Settlement exploration anchors and place references have distinct visible labels and limitations. Province names, supported interests and primary actions replace raw ranking scores; internal reasons remain inspectable in a disclosure.
- Survey controls use one column on narrow screens, readable native text and larger touch targets. Consent remains explicit and unchecked by default.
- Native section links, focus targets and header scroll margins improve keyboard navigation. Selecting a destination moves to transport; Continue opens the existing account panel.
- Loading feedback and recommendation errors appear beside the action that caused them. The same action can retry after a network failure.
- Transport summaries use source-backed hub names/IATA codes, readable area and mobility labels. Account/order copy clearly points to simulated transactions without claiming real payment.
- Newly rendered Travel Packs use Vietnamese section/day labels and explicit UTC+7 transport times. Source IDs, attribution, uncertainty, receipt snapshots and fee separation are retained.

The same browser walkthrough measured the following document heights, with the full national library collapsed in the refined flow:

| State | Before, 390px | Final, 390px | Before, 1440px | Final, 1440px |
|---|---:|---:|---:|---:|
| Initial survey | 30,959 | 4,040 | 10,655 | 3,023 |
| Hanoi itinerary | 37,214 | 10,537 | 15,081 | 7,460 |

These are observed page heights for the specified state, not a general performance benchmark. Large type, deliberate whitespace and detailed provenance remain intentional.

## Visual review and customer walkthroughs

Actual final-build screenshots were visually inspected across **360, 390, 768, 1024, 1440 and 1920px**, covering homepage, survey, discovery, transport, itinerary and commerce. The native library and transaction sections remain readable; no material responsive overflow or interaction-blocking overlap was observed. Physical mouse hit-target clicks and keyboard Enter navigation were tested. The transaction heading remains below the fixed header.

Supplemental computed contrast samples: primary ink/paper **16.51:1**, survey explanatory text **5.28:1**, consent text **7.11:1**, reference-kind label **5.28:1**, primary button **16.51:1**. Selected native-control labels fit their measured available widths at all six sizes, including 360px. This is a targeted contrast/readability assessment, not a full WCAG audit. Native browser viewport emulation does not certify physical devices or screen readers.

| Scenario | Actual result |
|---|---|
| A — Hanoi culture | Nine source-grounded stops across three days; simulated transport, human-readable source hubs and estimated activity windows. |
| B — Da Lat nature/relaxation | Six stops at a slower pace; modeled flight/coach choices and minibus preference accepted; accommodation remains an editorial area reference. |
| C — Da Nang–Hoi An | Eight stops, separated geographic areas; explicitly partial time-constrained composition. No invented stop fills the gap. |
| D — Purchased journey | Homepage → survey → recommendation → composition → registration/login → explicit account attachment → persistent journey → server quote → pending order → `paid_demo` → actual PDF download → logout/login → reopened journey/order. |
| E — Security/failure | Foreign Pack download returns 404; cross-origin mutation returns 403; logout clears owned result/recommendations; network failure is visible and retry succeeds; discovery-only destinations cannot be composed. Existing auth/commerce/payment regressions and API tests cover stale sessions, account changes, invalid IDs, unavailable AI, failed simulation, tampering and immutable snapshots. |

The new production-browser verifier passes **40 assertions**, preserving the original 34 checks and adding meaningful navigation/library/failure tests. No uncaught browser exception was recorded. Existing DEMO-01–05 browser suites pass **25 / 26 / 25 / 32 / 34** assertions respectively. An initial DEMO-02 run timed out after 13 assertions waiting for its account-change broadcast. The unchanged test passed all 26 assertions when rerun alone; both records are preserved. This intermittent automation observation was not hidden or addressed by weakening assertions.

The unchanged cinematic integration suite passes history/back-forward, repeated open/close, focus containment, day-tab keyboard controls, mobile keyboard viewport, reduced motion, no-JavaScript fallback and eight responsive viewport checks. Six homepage entry/exit measurements preserved scroll position exactly. It recorded no page errors, console errors or failed requests. The legacy illustrative creative experience remains separate from verified inventory.

## Data, AI and simulation honesty

The fixture still contains **170 source-backed geographic identities in 34 COD units**, including **44 settlement exploration anchors**. These are editorial references, not 170 independently verified attractions, popularity rankings, publicly cleared inventory or nationwide full itinerary coverage. Some anchors remain editorially weaker than attraction-level entries; no unsupported replacement or new acquisition was attempted. Full composition remains limited to Hanoi, Da Lat and Da Nang–Hoi An. R1/R2 status, zero R3, unknown hours/access/prices/availability and representative-point limitations are preserved.

This acceptance used **deterministic-preview** throughout. The previous phase's three synthetic live intent calls remain historical evidence only; the unchanged ledger contains three calls with SHA-256 `5e2e56247e0b0645ca7ede3c339c2f5efcbc1c2b24b555c6182f863236c58864`. **New Gemini calls: 0.** Provider flags remain disabled; consent with an unavailable/disabled provider truthfully returns local fallback. No source inventory was transmitted to a model.

Transport schedules/fares remain synthetic and non-bookable. Local mobility is estimated. The 100,000 VND fixture remains a server-authoritative demonstration fee for ADORA's own service only; simulated transport is excluded. Payment remains `paid_demo`, not bank settlement or fulfillment. No supplier ticket, PNR, booking, real payment or tax invoice is claimed.

## Travel Pack and immutable history

The final authenticated download is seven pages / **123,996 bytes**, SHA-256 **`1a9a5463f7f5afa16e7a0bdb362f5350415d355de2eb1e6cf2202e697ac86424`**. Cover, transport, day itinerary, budget and receipt pages were rasterized and visually reviewed. Vietnamese Unicode, page separation, source notices, estimated-cost/ADORA-fee separation and demo disclosures render correctly. Returning download is byte-identical and `Cache-Control: no-store`; another account receives 404.

The immutable database-approved engine identity remains `demo05-chromium-v1`. A separate visible template version, `showcase-editorial-v2`, identifies the presentation change. An intermediate attempt to change the engine identity was correctly rejected by the write-once document trigger. The accepted migration/trigger was not altered: the engine profile was retained. An initially smaller secondary English summary caused PDF text tokenization to fail the existing exact test; its legible 11px size was restored and the assertion was preserved. Final focused PDF tests and the full API selection pass.

The pre-refinement cached Pack remains byte-identical after restart: SHA-256 `99fcaec62a3271cebf3d5f27fe8098d7ae54a4dd3076737b8bf48c3ab6d35d6c`. The new integration assertion also verifies cached bytes survive a future renderer setting. Purchased snapshots, receipt evidence and historical cache entries are not regenerated from changed current data.

## Regression and integrity evidence

All evidence below is retained under `adora-data-workspace/product-showcase-20261129`:

| Check | Actual final result | Evidence |
|---|---|---|
| Focused API / real PostgreSQL selection | 454 passed, zero failure/error/skip, 46.66s | `api-accepted.xml`, `.log` |
| Additional authorization/rate-limit selection | 12 passed, zero failure/error/skip, 2.41s | `security.xml`, `.log` |
| PDF-focused verification | 2 passed, 2.73s; included in the broader selection | `pdf-focused.xml`, `.log` |
| Web units | 68 passed, zero failure/skip | `final-units.log` |
| TypeScript | PASS | `final-types.log` |
| ESLint | PASS; 16 inherited creative-lab image warnings | `final-lint.log` |
| Strict Python typing | PASS, 90 source files | `final-typing.log` |
| Ruff / changed Python format | PASS | `ruff.log`, `format.log` |
| Production build / runtime health | PASS | `final-build.log`, `final-start.log` |
| Schema / Alembic | PASS, unchanged `0005_travel_pack` | `schema-audit.log`, `alembic-check.log` |
| Both historical batches | `replay_identical` | Two `*-replay.log` files |
| New production walkthrough | 40 assertions PASS | `final-walkthrough/results.json` |
| Existing demo browsers | 25/26/25/32/34 PASS | `regression-demo01`, `regression-demo02-confirm`, `regression-demo03`–`05` |
| Cinematic integration | PASS, zero browser errors; videos decode | `cxp-scratch/cxp04f_evidence_manifest.json` |
| Responsive labels / targeted contrast | PASS | `visual-detail/results.json` |
| Historical policies / fixtures / archive | Exact bytes preserved | `preservation.json`; final Git evidence |

Relevant execution commands included `corepack pnpm@12.16.1 --filter @adora/web test`, `typecheck`, `lint` and `build`; project-local `python -m pytest` with isolated database configuration and the selected API/security modules; `python -m ruff check`; changed-file `ruff format --check`; strict `mypy` with the API configuration; Alembic check and schema audit against the attested runtime. Historical replay uses `tools/travel-data/run.py replay` for DATA-01A and `tools/travel-data/harden.py replay` for final-v2. No dependency upgrade, generated API change or migration was required.

Browser commands use `ADORA_WEB_URL=http://127.0.0.1:3121`, an explicit external `ADORA_VERIFY_OUTPUT`, and `node scripts/verify_product_showcase.mjs` / unchanged `verify_demo01.mjs`–`verify_demo05.mjs`. The cinematic command is `node scripts/verify_cxp04c_integration.mjs` with external output/scratch paths. No assertion was removed, weakened or skipped. Historical travel-data source was unchanged; its full unit suite was not unnecessarily repeated in this UX task, while both retained batch replays were executed.

## Owner review package

External ZIP: `F:\Coding\Adora System Mega Project\adora-data-workspace\product-showcase-20261129\ADORA_PRODUCT_SHOWCASE_REVIEW_PACKAGE.zip`

- Size: **9,163,074 bytes**; **69 files**; ZIP CRC and every manifest-listed artifact SHA-256 verified.
- ZIP SHA-256: **`8e09c080cdb966357563a457b47c68e926dd8e29c633ce50cc6568b956c0200c`**.
- Internal `manifest.json` SHA-256: `87051cbac6d389660d9c658f468cafdd2f533ae4e2ccac546be28ebc4223171e`.
- Open `index.html` in the unpacked `review-package-final` directory for screenshot/video/PDF navigation. The manifest records exact relative paths, sizes, hashes, build ID and reviewed source hashes.
- Representative files: `screenshots/homepage-1440.png`, `survey-390.png`, `recommendations-hanoi-1440.png`, `transport-dalat-1440.png`, `itinerary-hanoi-768.png`, `login-1440.png`, `saved-journey-1440.png`, `checkout-1920.png`, `payment-390.png`, `library-clean-1024.png`; `documents/ADORA-DEMO-Travel-Pack.pdf`.
- `videos/planning-condensed.webm` contains 116 actual pre-authentication browser frames at 6fps, letterboxed across viewport changes. Credential entry is excluded. It is a condensed capture, not a real-time full payment recording. A frame decode was verified. The cinematic desktop/mobile recordings are 15.9s / 11s and independently decode-verified.

The package contains redacted synthetic-account screenshots only, compact authored findings/verification summaries and final-build captures. It excludes credentials, cookies, browser profiles, private environment files, raw source datasets, model payloads and the protected archive. Failed/intermediate run evidence remains separately retained, not presented as final showcase captures. The ZIP binds reviewed source hashes and the starting release; the actual resulting showcase commit is verified and returned in the final handoff.

## Exact reviewed Git inventory and closure

Thirteen authorized text paths, including this report:

```text
apps/web/src/components/planner/composition-summary.tsx
apps/web/src/components/planner/customer-journeys.tsx
apps/web/src/components/planner/reference-planning-workspace.tsx
apps/web/src/components/planner/reference-planning.css
apps/web/src/components/planner/service-checkout.tsx
apps/web/src/components/planner/smart-travel-panel.tsx
apps/web/src/lib/smart-travel.test.ts
apps/web/src/lib/smart-travel.ts
docs/reports/ADORA_PRODUCT_SHOWCASE_UX_ACCEPTANCE_REPORT.md
scripts/verify_product_showcase.mjs
services/api/app/modules/service_commerce/travel_pack.py
services/api/app/modules/service_commerce/travel_pack_template.html
services/api/tests/test_demo05.py
```

The closure procedure stages only this explicit allowlist using command-local `core.autocrlf=false`, checks exact staged blob bytes, all historical policies, staged whitespace, secrets and archive exclusion, then creates the authorized `feat(showcase): finalize Adora product experience` commit. No empty or prior-closure commit is needed. Its actual full SHA/parent, exact committed inventory, blob checks and final status are recorded after creation in external `final-git-state.json` and the owner-facing handoff; this report does not invent a self-referential commit SHA.

## Remaining limitations and boundaries

Internal showcase acceptance does not clear public data redistribution, commercial publication, production hardening or approved public pricing. National discovery is geographic/editorial; operational feasibility, opening hours, availability and entrances remain unverified. Outside the three pilot clusters, full planning is unsupported. Email verification/recovery delivery, real payment gateway/settlement, supplier inventory/bookings and legal invoicing remain unavailable. Some detailed source/assumption disclosures remain English. No physical-device, screen-reader or comprehensive accessibility certification is claimed. The transient broadcast-test timeout remains disclosed.

Supabase/shared production access and writes **0**; new Gemini calls **0**; new source acquisition **0**; migrations **0**; public deployments **0**; pushes/merges/branch changes **0**; protected archive/historical batch mutations **0**. Local synthetic accounts, saved journeys, demo orders and simulated transactions were created only in the verified disposable environment. The internal runtime is retained for owner review without deleting its state.
