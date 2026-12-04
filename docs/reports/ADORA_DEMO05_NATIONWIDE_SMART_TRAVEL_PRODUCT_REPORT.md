# ADORA DEMO-05 — Unified smart travel product

2026-11-29, Asia/Bangkok. **INTEGRATED PILOT READY / NATIONAL COVERAGE PARTIAL.** The three-cluster customer workflow functions through the production Next.js build, FastAPI and a fresh isolated PostgreSQL database, including simulated payment and a Unicode Travel Pack. Discovery has **15 source-backed entries of the 170 target**, not verified nationwide completeness. Live AI remains **UNVERIFIED; zero Gemini calls**.

## Baseline and reuse

Starting branch: `feature/adora-data01-travel-knowledge`. Actual HEAD `4b6c1a50add766df8e4f21680ea45e35bd093a09`, parent `70717deec75e782f5e22828edec2675d6b8a2af8`, subject `feat(demo): deliver simulated payments and demo billing`. The actual 24 committed paths and working bytes matched DEMO-04's allowlist. Initial status contained only the protected untracked owner archive. No missing prior commit was fabricated or created.

Read root/web AGENTS.md, accepted DEMO-01–04 reports, existing planning/identity/journey/commerce/payment contracts and installed Next.js documentation. Reused the root in-memory reference draft, 407 eligible pilot activities, original grounding validator, customer authentication/BFF, owner-bound saved journeys, optimistic revisions, signed service quotes, immutable service orders, synthetic payment events and original demo receipt. No identity, operational Catalog, booking or Gemini architecture was replaced.

The primary invitation now enters `/ai-planner?mode=smart`. Original scripted Atelier and `/ai-planner?mode=reference` remain explicitly accessible and regression-tested. Homepage choreography, motion engine, typography and CXP behavior are preserved. No new framework, package or dependency lock change.

## Source acquisition, licensing and actual coverage

Discovery reuses 15 individually selected identity references from accepted `coverage-20261126-final-v2`: **12 R1, three identity-only R2, zero R3**. Five choices each for Hà Nội, Lâm Đồng (Đà Lạt) and Đà Nẵng (including Hội An). These are editorial representatives, not popularity rankings, independently verified operating businesses or operational inventory. Names, coordinates, namespaced IDs, original geometry semantics, province assignment, provider/field lineage, licenses and snapshot hashes are retained. All 15 selected entries retain ODbL-1.0 obligations; the wider 407-activity pilot also retains its original source-specific policies. No ambiguous/quarantined record was promoted.

A single bounded Wikidata tourism query (LIMIT 200) returned **HTTP 403**, 141 bytes. It was stopped without proxy/identity rotation or access circumvention. No Wikidata records were adopted; the cause of the rejection was not inferred. [Wikidata's access guidance](https://www.wikidata.org/wiki/Wikidata:Data_access) informs the bounded approach, not permission to bypass restrictions. The Vietnam-only OurAirports endpoint failed with `ConnectError`. Its documented official static mirror succeeded: decoded airport CSV **12,765,913 bytes**, SHA-256 `5bdf57b6b57221cdd4f527aab5d052a08553af7d2a808425b98765e9e144bc52`. HEAD advertised 3,902,274 bytes; decoded-size and transfer-size semantics differ, and actual wire bytes were not measured. A 16 MiB decoded cap was enforced. Raw data remains external.

Only four airport rows were adopted: HAN/VVNB, SGN/VVTS, DLI/VVDL and DAD/VVDN. [OurAirports publishes the data as public domain without an accuracy guarantee](https://ourairports.com/data/); its [official data mirror](https://davidmegginson.github.io/ourairports-data/) supplies the snapshot. Hub identity/coordinates are `source_backed`, with observation date 2026-11-29, original row IDs and snapshot checksum. They do not verify operations, seats or a particular route. No nationwide PBF extraction, scraping campaign or new Overture query occurred. Public source discovery here was authorized; it is distinct from production/provider access.

All **34 unique COD units** come from the accepted v02/2025-09-25 matrix. COD humanitarian geography remains a reference, not independently certified cadastral accuracy. Familiar cluster names stay separate from provincial codes, transport hubs and operational Destination UUIDs. No operational UUID was assigned. A zero count means no reviewed discovery entry, not no tourism activity.

Every row below has a five-entry editorial target. All shortfalls share reason S: no reviewed pilot identities for that unit; bounded supplementary discovery was unavailable, and missing identities/coordinates were not invented.

| Accepted COD name | Code | Entries / 5 | Shortfall | Reason |
| --- | --- | ---: | ---: | --- |
| Hà Nội | VN01 | 5 | 0 | None |
| Cao Bằng | VN04 | 0 | 5 | S |
| Tuyên Quang | VN08 | 0 | 5 | S |
| Điện Biên | VN11 | 0 | 5 | S |
| Lai Châu | VN12 | 0 | 5 | S |
| Sơn La | VN14 | 0 | 5 | S |
| Lào Cai | VN15 | 0 | 5 | S |
| Thái Nguyên | VN19 | 0 | 5 | S |
| Lạng Sơn | VN20 | 0 | 5 | S |
| Quảng Ninh | VN22 | 0 | 5 | S |
| Bắc Ninh | VN24 | 0 | 5 | S |
| Phú Thọ | VN25 | 0 | 5 | S |
| Hải Phòng | VN31 | 0 | 5 | S |
| Hưng Yên | VN33 | 0 | 5 | S |
| Ninh Bình | VN37 | 0 | 5 | S |
| Thanh Hóa | VN38 | 0 | 5 | S |
| Nghệ An | VN40 | 0 | 5 | S |
| Hà Tĩnh | VN42 | 0 | 5 | S |
| Quảng Trị | VN44 | 0 | 5 | S |
| Huế | VN46 | 0 | 5 | S |
| Đà Nẵng | VN48 | 5 | 0 | None |
| Quảng Ngãi | VN51 | 0 | 5 | S |
| Gia Lai | VN52 | 0 | 5 | S |
| Khánh Hòa | VN56 | 0 | 5 | S |
| Đắk Lắk | VN66 | 0 | 5 | S |
| Lâm Đồng | VN68 | 5 | 0 | None |
| Đồng Nai | VN75 | 0 | 5 | S |
| TP. Hồ Chí Minh | VN79 | 0 | 5 | S |
| Tây Ninh | VN80 | 0 | 5 | S |
| Đồng Tháp | VN82 | 0 | 5 | S |
| Vĩnh Long | VN86 | 0 | 5 | S |
| An Giang | VN91 | 0 | 5 | S |
| Cần Thơ | VN92 | 0 | 5 | S |
| Cà Mau | VN96 | 0 | 5 | S |

Final new fixtures use UTF-8/LF; `fixture-serialization.json` proves CRLF-to-LF conversion preserved their exact parsed data. Physical hashes below are final; historical policies/batches were not normalized. Compact fixtures are `data/demo05/discovery.json`, `hubs.json`, `transport.json`. They contain no long third-party descriptions, source HTML or copied imagery. Entries explicitly set internal-only and public-publication-ineligible. Source-specific ODbL/Overture/COD/first-party obligations remain separate; neither this demo nor displaying attribution supplies public/commercial redistribution clearance.

| Fixture | Bytes | Physical SHA-256 |
| --- | ---: | --- |
| `discovery.json` | 42035 | `7f811ad3ecca7c9bd2676e87d90f6aa948b0ae4e6be3b612ccbba9d34265a787` |
| `hubs.json` | 2694 | `9d61f2450e79ed6e68c0fef8e499051df43f8321e99dc1f5b28f3972a6d93dfa` |
| `transport.json` | 6908 | `0b6cfb6809a81c04f078ea3d89fb777c2a01bb345a523b477420999def02ddcb` |

## Intent and recommendation behavior

Ten named intents: relaxation, nature, culture, discovery, adventure, family, wellness, entertainment, food, romantic. Meanings are versioned in `smart.INTENTS`; entry tags are explicitly editorial taxonomy inferences. Wellness means rest, not medical treatment; family/food tags do not certify child suitability or restaurant/menu availability. Unsupported specialist requirements are not manufactured.

Ranking is deterministic: 40 points per matched editorial tag, eligible planning depth capped at 30, +20 for a modeled connection (otherwise -100), a short-trip/long-door-time penalty and a small slow/relaxation affinity. Origin, duration, pace and budget affect modeled access/option ordering; group size scales vehicle/cost assumptions and is disclosed in reasons rather than certifying capacity. Budget compares illustrative transport, not an unverified total trip price. The UI exposes scores/reasons; there is no model-based semantic inference or invented popularity claim.

## Synthetic transportation and local composition

`demo05-transport-v1`: **18 directed templates — 10 flight, eight coach — using two fictional ADORA-owned study profiles**, not the larger suggested carrier/template budgets. Reverse directions are explicitly modeled. No DAD–DLI direct connection is invented. No provider branding, integration, PNR, barcode or ticket exists. Coach pickup points are simulated meeting areas near source-backed airport references, not verified coach terminals.

Same request/date/configuration produces the same options: Asia/Ho_Chi_Minh via IANA timezone data, explicit +07:00 timestamps, fixed authored departure/duration/fare/buffer assumptions. `simulated`, `provider_confirmed=false`, `bookable=false`. `source_backed` applies only to hub geography; local legs are `estimated`. No geometry-derived straight-line distance is relabeled driving time. Flight/coach durations are authored reference assumptions, not a verified real route schedule.

Choice ordering compares illustrative cost when budget-low and authored door-to-door duration otherwise. The user can choose another modeled option. A proposed local car/minibus category scales estimated vehicles by four/eight travelers; these are not supplier capacity facts. Arrival/departure allowances, local 35-minute travel blocks, inter-area 90-minute blocks, rest and daily windows constrain existing grounded suggestions. Longer coach returns extending beyond the requested final day explicitly make the result partial. There is no per-date schedule database expansion.

Accommodation is an explicitly editorial area around a real reference point, not a fabricated hotel. Day-local legs refer to source anchors near the current activity group. Actual room price, availability, entrance and operational suitability stay unknown. Illustrative transport subtotal includes modeled intercity fares and local group legs only; total trip price remains null. The ADORA service fee is never increased by these estimates.

## Time-aware scenarios and supported changes

Composer supports 2–7 days and derives nights as the requested stay minus one; travel extending beyond the stay is disclosed. Activities stay grounded in original eligible source IDs and preserve their R1/R2 status, per-area grouping and 60-minute visit estimates. Daily time fitting reserves rest and travel blocks, bounds departure/arrival windows and leaves unfilled time open. It is provisional time fit, not proof of opening hours, access, real road routing or operational feasibility.

| Scenario | Actual result, default SGN origin / 2026-12-10 |
| --- | --- |
| Hanoi culture, 3 days, balanced | 9 distinct source-backed stops, 3/3/3; complete reference capacity |
| Da Lat nature/relaxation, 3 days, slow | 6 stops, 2/2/2; flight/coach alternatives; car/minibus preference supported |
| Da Nang–Hoi An, 3 days, balanced | 8 stops, 3/3/2; separate geographic days; **partial**, final transfer reduces capacity |
| Two-day / one-night request | Supported bounded composition; counts depend on route/time/reference compatibility |
| DAD origin to Da Lat / unmodeled direct flight | Unsupported or rejected choice; no invented connection |
| Inverted time windows / invalid dates / invalid intent count / fabricated source IDs | Rejected or honest unsupported result, never fabricated operational facts |
| Exclude a selected activity | Regeneration omits that source identity and validates the replacement pool |

Configuration identity combines discovery, route and hub fixture physical hashes. The server places it in the composition request bound by the signed generation receipt; a stale fixture identity cannot silently adopt changed transport/discovery data during saving. Client output validation also checks source/day alignment, time conflicts and the illustrative subtotal.

## Persistence, commerce and immutable purchased documents

Minimal optional composition fields extend the existing reference result/save contract. Old HMAC generation semantics remain when composition is absent. Save validates the signed request, original source-grounding proposal and configuration identity, then recomposes server-side into the existing `AtelierSession.preferences`. Stored composition contains only selected references/provenance and planning choices, not the bulk dataset. Existing owner filters, revision conflicts and stale-source handling remain.

Checkout locks/revalidates the owned journey and captures its exact composed result/revision into new `adora.service_order_journeys` in the same transaction as the existing service order/idempotency record. Service money remains the original trusted **100,000 VND illustrative local fixture**. Later journey changes cannot change this snapshot. A real database test changed the saved journey from three days/revision 1 to two days/revision 2 before payment; the resulting Travel Pack still contained the original three-day order snapshot.

New additive revision `0005_travel_pack` follows immutable 0004. No accepted 0001–0004 artifact changed. Fresh attested `adora-demo05-local-pg` / `adora-demo05-local-redis` use loopback 55445/56392; PostgreSQL 17.5 with retained PostGIS image. Random credentials/token and matching database comment are external, process-scoped; ordinary/root `.env` was not edited. Base-to-head, Alembic check/audit, empty-local downgrade to 0004, re-upgrade and final audit passed. Final schema: **34 tables, 317 columns, 9 critical composite foreign keys, 12 critical indexes, revision `0005_travel_pack`**. Evidence-bearing downgrade refuses to discard purchased snapshots. No Supabase/shared database access occurred.

Snapshot payload/hash are immutable. Document bytes/hash/renderer can be populated only once, after order `paid_demo`, with a matching database SHA-256 and 2 MiB limit. Travel Pack retrieval first authenticates and locks the owned order, verifies successful simulation evidence and snapshot integrity, then returns/caches the document. Another customer receives 404; unpaid or legacy orders without a composed snapshot receive a truthful conflict. No document is regenerated from a mutated current journey. Original DEMO-04 receipt function/evidence remains unchanged.

## Travel Pack, Unicode and security

`demo05-chromium-v1` uses the existing installed Chrome renderer and installed system fonts (Arial/Georgia), with no dependency install or raw font asset added to Git. Escaped authored HTML has no scripts, remote CSS/images or supplier logos. Output/profile paths are task-owned temporary directories under explicitly configured external storage; only these temporary files are cleaned. Rendering is bounded to one worker per API process, a 25-second timeout and 2 MiB output. The BFF retains strict Origin/account/no-store controls and allows a bounded 30-second document request.

The actual customer download is a **7-page, 122,742-byte A4 PDF** in the inspected accepted example. The final LF-fixture browser rerun downloaded a 122,753-byte pack for its separate immutable transaction; both examples are retained. Vietnamese cover and source names rendered correctly and were extracted with existing Poppler tools. Cover, itinerary and transaction sections were visually inspected. It includes dates/stay, original journey revision, selected transport, local legs, accommodation area, source-backed daily stops, separate illustrative transport budget, actual demo-service fee, immutable simulated transaction reference and receipt section. Original DEMO-04 receipt SHA-256 links the receipt evidence. All travel cards say **DEMO — NOT VALID FOR TRAVEL**; receipt says **NOT A TAX INVOICE — NO REAL PAYMENT COLLECTED**.

Renderer repeat tests produced identical physical bytes after fixed-length metadata normalization. Metadata creation/modification dates deliberately normalize to 2000-01-01 for determinism; the visible transaction timestamp comes from the immutable event and is authoritative for this synthetic record. Completed bytes are cached immutably across future renderer changes. Cross-platform/Chrome-version byte reproducibility and PDF accessibility certification are not claimed; Poppler reports tagged PDF, but no screen-reader session was performed.

Live AI: **UNVERIFIED**, disabled and not called. Existing provider abstraction/tests are preserved; this is explicitly deterministic recommendation/planning. No customer/source data was sent to Gemini. Source labels are React text/HTML-escaped document content, not executable instructions; forged proposals and source-content injection are tested. No real supplier, payment gateway, money, refund, tax invoice, valid ticket or production import was introduced.

## Actual regression and visual evidence

External evidence root: `adora-data-workspace/demo05-evidence/`. No logs, PDFs, screenshots, browser profiles, raw source CSV or private runtime configuration are committed.

| Gate | Actual result / evidence |
| --- | --- |
| Focused new/prior demo API tests | 50 passed before final configuration-binding case; `focused-api.xml` |
| Final API/database regression | **420 passed, 0 failed/errors/skips**, 29.49s; `final-api.xml`; DEMO-01–04, new composition/PDF/security cases, identity, Atelier/provider contracts, ORM/safety, Catalog/partner/spatial |
| Separate security primitives/rate-limit/authorization | **12 passed**, 0 failures/skips; `security.xml` |
| Existing focused travel-data suite | **112 passed**, 0 failures/skips, 48.483s; `travel-data.xml`; isolated fixtures, no nationwide acquisition |
| Web units | **66 passed**, 0 failures/skips; new discovery and simulation/request boundary checks |
| TypeScript / generated API client | PASS; OpenAPI generation, client build and web typecheck |
| ESLint | PASS; 16 inherited image warnings in unchanged creative-lab files, no new warning |
| Ruff / strict mypy | PASS for full app/tests lint; mypy app + new test: 88 files |
| Ruff formatting | PASS on changed Python app/test paths; existing Alembic exclusion preserved. Unrelated inherited formatting drift is not silently rewritten |
| Next production build | PASS; 25 page entries; unchanged Google Fonts used |
| New complete browser product | **32 assertions passed**, `browser-final-bytes/results.json`; actual Next/BFF/FastAPI/PostgreSQL, all three compositions, auth/save/reopen, authoritative fee, simulated payment, physical download, byte-identical replay and foreign-account denial |
| Unchanged DEMO-01/02/03/04 browser suites | **25 / 26 / 25 / 32 assertions passed**; `demo01-final-regression` through `demo04-final-regression` |
| Unchanged CXP suite | Exit 0; six scene entry points, history/scroll/focus, mobile, reduced motion, no-JS and eight widths; recordings decoded; `cxp-closure-regression/cxp04f_evidence_manifest.json` |
| Accepted DATA-01A / B-01 replay | Both `replay_identical`; accepted curated parent semantic hash unchanged |

Commands use `services/api/.venv/Scripts/python.exe`, `corepack pnpm@12.16.1`, the existing test scripts and external process-scoped configuration. No assertions were removed/weakened. Tests prove owner isolation, receipt/configuration tampering rejection, source/coordinate/province/duplicate failures, unsupported routes/time windows, exact money separation, immutable post-edit purchase snapshots, write-once cache, real PDF Unicode/escaping and deterministic repeat. Prior commerce/payment concurrency tests still execute on real local PostgreSQL.

Actual desktop/mobile/tablet visual review includes `browser-release/scenario-hanoi.png`, `scenario-dalat.png`, `scenario-danang-hoian.png`, `discovery-390.png`, `discovery-768.png`, `transaction-390.png`, `transaction-768.png`, and `travel-pack-cover.png` / `travel-pack-day.png`. Overflow passed 360/390/768/1024/1440/1920. Scoped scroll margins prevent the old header/transaction-heading overlap. Visual review caught late-loaded cinematic CSS overriding paper/ink colors; a stronger reference-only selector corrected it, with a contrast assertion. Account-bound recommendation components now remount on ownership change, with explicit logout-state clearing assertion. Earlier successful evidence before those fixes is retained but not substituted for final evidence. One final verifier wait was corrected to await the refreshed paid-demo order state; its acceptance assertion was retained. No physical-device or assistive-screen-reader certification is claimed.

## Preservation, limitations and next product decision

All 11 accepted policy physical hashes, 31 retained input pins, historical output manifests and both batch replays match. Canonical migrations and prior reports remain unchanged. Protected archive SHA-256: `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`; untracked, unstaged, unchanged. Machine-readable proof: external `integrity.json`.

Production database accesses/writes/migrations **0**; Gemini calls **0**; real payment/provider calls **0**; nationwide extraction **0**; R2/R3 promotions **0**; deployment, merge and push **0**. Authorized local database/synthetic account/order/simulation/document-cache writes and bounded public-source requests did occur. Those are not represented as zero network/data acquisition.

Remaining blockers to nationwide/public readiness: **155 additional reviewed discovery identities across 31 uncovered units**, permitted source access/province/field evidence, source-specific public/commercial permission decisions, richer operational enrichment, verified live-AI transmission permissions and execution, approved real prices/tax terms, email/recovery/production runtime review and any real supplier/payment integration. The two synthetic carrier profiles and 18 templates intentionally fall short of suggested inventory sizes. Partial plans remain partial; no road optimizer, child suitability, hotel availability, verified entrances or R3 eligibility is claimed. Existing latest-50 listings remain bounded demo UI. Old orders without composition snapshots retain their old receipt and do not acquire fabricated Travel Packs.

Local product: `http://127.0.0.1:3120/ai-planner?mode=smart`, API loopback 8115. Public launch and further source acquisition need separate owner scope. No next phase is started automatically.

## Exact Git inventory and conditional local closure

Single authorized subject: `feat(demo): deliver nationwide smart travel experience`, parent `4b6c1a50add766df8e4f21680ea45e35bd093a09`. The actual full resulting SHA, parent and exact committed inventory are returned in the final owner-facing handoff and recorded externally in `final-git-state.json`; a report cannot contain its own commit hash. No prior DEMO-04 closure commit was needed.

Exactly 37 reviewed text paths:

```text
apps/web/src/app/ai-planner/page.tsx
apps/web/src/app/api/customer/route.ts
apps/web/src/app/api/smart-travel/route.ts
apps/web/src/components/concierge/concierge-atelier-experience.tsx
apps/web/src/components/planner/composition-summary.tsx
apps/web/src/components/planner/customer-journeys.tsx
apps/web/src/components/planner/demo-payment.tsx
apps/web/src/components/planner/reference-planning-workspace.tsx
apps/web/src/components/planner/reference-planning.css
apps/web/src/components/planner/smart-travel-panel.tsx
apps/web/src/lib/reference-planning.ts
apps/web/src/lib/reference-session.ts
apps/web/src/lib/smart-travel.test.ts
apps/web/src/lib/smart-travel.ts
data/demo05/discovery.json
data/demo05/hubs.json
data/demo05/transport.json
docs/reports/ADORA_DEMO05_NATIONWIDE_SMART_TRAVEL_PRODUCT_REPORT.md
infrastructure/db/sql/0005_travel_pack_snapshots.sql
packages/api-client/src/schema.d.ts
scripts/verify_demo05.mjs
services/api/alembic/versions/0005_travel_pack_snapshots.py
services/api/app/api/router.py
services/api/app/core/config.py
services/api/app/domain/models/__init__.py
services/api/app/domain/models/order_journey.py
services/api/app/infrastructure/schema_audit.py
services/api/app/modules/demo_planning/journeys.py
services/api/app/modules/demo_planning/schemas.py
services/api/app/modules/demo_planning/smart.py
services/api/app/modules/demo_planning/smart_schemas.py
services/api/app/modules/service_commerce/service.py
services/api/app/modules/service_commerce/travel_pack.py
services/api/app/modules/service_commerce/travel_pack_template.html
services/api/tests/test_database_safety.py
services/api/tests/test_demo05.py
services/api/tests/test_orm_foundation.py
```

Staging must use only this explicit allowlist with reviewed UTF-8/LF bytes, matching Git blobs and clean staged whitespace. Expected final status: solely `?? docs/reports/assets/unrestricted-creative.zip`. No amendment, extra closure commit, branch switch, merge or push.
