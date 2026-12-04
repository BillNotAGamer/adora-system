# ADORA PE-00 — Atelier Integration, Travel Data, Database & API Contracts

**Status:** Proposal (Discovery Only — No Code or Migrations Executed)  
**Date:** 2026-11-24

---

## 1. Atelier Integration Contract Map (Phase B)

Audit of `apps/web/src/lib/concierge-atelier/types.ts:1-149`, `engine.ts:1-1045`, `concierge-provider.tsx:1-327`, and `concierge-atelier-experience.tsx:1-140` shows that the frontend already cleanly separates 5 phases (`invitation`, `discovery`, `interpretation`, `reveal`, `refinement`), 6 preference keys (`intention`, `companions`, `destination`, `duration`, `budget`, `accessibility`), 3 provenance states (`confirmed`, `inferred`, `missing`), 5 refinement toggles, and an illustrative VND breakdown.

### Source-of-Truth Policy
- **Server-authoritative session state**: Once live mode is enabled, PostgreSQL owns `session_id`, confirmed/inferred/missing `preferences`, message transcript, `itinerary_id`, and `revision_number`.
- **Frontend `AtelierState` role**: Preserves the exact UI shape (`ConciergeAtelierExperience` & `AtelierJourneyCanvas` require zero visual redesign), replacing local `buildAtelierJourney()` / `atelierReducer()` side-effects with server-returned projections while keeping client-only UI state (`activeDay`, `mobileView`, `draft`, `isOpen`, `loadingState`) local.

### Operation-by-Operation Contract Map

| # | User Interaction | Current Frontend Transition (`engine.ts`) | Proposed Backend Operation | Input Schema | Output Schema | Validation Boundary | Error Handling | Persistence | AI Necessary? |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Click "Bắt đầu" or preset chip | `start` (`engine.ts:654-700`) | `POST /api/v1/atelier/sessions` | `{ preset_intention?, destination_slug?, locale }` | `{ session_id, phase, preferences[], messages[], next_question }` | Pydantic enum check on `preset_intention` | 429 rate-limit / 503 fallback notice | Create `atelier_sessions` + initial `atelier_messages` | **No** (deterministic fast start) |
| 2 | Select choice & continue / skip | `select_choice`, `next_step`, `skip_step` (`engine.ts:702-841`) | `POST /api/v1/atelier/sessions/{id}/turns` (structured answer) | `{ kind: "choice"|"skip", key, values?, idempotency_key }` | `{ session_id, phase, preferences[], messages[], next_question }` | Allowlisted `PreferenceKey` + choice IDs; max 2 intentions | 409 idempotency mismatch / 422 inline field error | Append user/assistant messages; upsert `atelier_session_preferences` | **No** (deterministic structured choices + companion inference) |
| 3 | Submit free-text Vietnamese note during discovery/interpretation | `submit_text` (`engine.ts:999-1043`) | `POST /api/v1/atelier/sessions/{id}/turns` (free-text) | `{ kind: "free_text", text (1..1000 chars), idempotency_key }` | `{ session_id, phase, preferences[], extracted_deltas[], messages[], unsupported_notes[] }` | Length 1..1000, strip control chars, prompt-injection delimiter | If Gemini fails/times out: preserve note, return honest notice | Persist message + extracted facts with `provenance: "inferred"` | **Yes (Gemini Fast)** — Vietnamese intent & preference extraction |
| 4 | Confirm inference or edit fact in Interpretation | `confirm_inference`, `edit_preference` (`engine.ts:846-863`) | `PATCH /api/v1/atelier/sessions/{id}/preferences` | `{ updates: [{ key, value, action: "confirm"|"override"|"clear" }] }` | `{ session_id, preferences[], warnings[] }` | Valid enum/range; explicit user overrides always mark `confirmed` | 422 validation detail; never discards unrelated answers | Update `atelier_session_preferences` atomically | **No** (deterministic user authority) |
| 5 | Generate / Reveal Journey | `reveal_journey` (`engine.ts:865-883`) | `POST /api/v1/atelier/sessions/{id}/generate` | `{ idempotency_key, destination_slug? }` | `{ session_id, phase: "reveal", journey: AtelierJourneyDTO, validation_report, revision_id }` | Server resolves active catalog places, validates Gemini output, computes VND | 429 / 503 / 504 -> show retry CTA + preserve session; never fake live AI | Persist `itineraries`, `itinerary_items`, `itinerary_revisions`, `ai_generation_logs` | **Yes (Gemini Planner + Deterministic Validator/Pricing)** |
| 6 | Apply refinement chip or free-text refinement | `apply_refinement`, `submit_text` (`engine.ts:885-1016`) | `POST /api/v1/atelier/sessions/{id}/refine` | `{ kind?: RefinementKind, free_text?, idempotency_key }` | `{ session_id, phase: "refinement", journey: AtelierJourneyDTO, revision_summary, unsupported_notice? }` | Negation/out-of-scope detection; feasibility & budget checks; max 1 repair | If request is unsupported (e.g., live booking/flights), return honest notice without mutating itinerary | Create new `itinerary_revisions` snapshot + update active items + `ai_generation_logs` | **Yes** (Gemini Fast interprets free-text refinement; Gemini Planner re-sequences; Pricing engine recalculates VND) |
| 7 | Recalculate budget only (e.g., traveler count / tier tweak) | `computeJourneyCost` (`engine.ts:363-469`) | `POST /api/v1/atelier/sessions/{id}/recalculate-budget` (or embedded in `/refine`) | `{ traveler_count, budget_tier, duration_days }` | `{ cost: AtelierCostBreakdownDTO }` | Integer bounds (`travelers 1..12`, `days 1..7`) | 422 bounds error | Update active revision metadata | **No** (100% deterministic Python arithmetic) |
| 8 | Save journey to user account | Missing in current frontend | `POST /api/v1/itineraries/{id}/save` (or bind guest session on login) | `{ title?, notes? }` | `{ itinerary_id, status: "active", saved_at }` | Requires `get_current_principal`; ownership check | 401 prompts login modal without losing draft | Attach `user_id`, set `status = 'active'` | **No** |
| 9 | List / Resume saved journey & revisions | Missing in current frontend | `GET /api/v1/itineraries`, `GET /api/v1/itineraries/{id}`, `GET /api/v1/itineraries/{id}/revisions` | Query `limit, offset` | `{ items: SavedItinerarySummary[] }` / full `AtelierJourneyDTO` | Strictly `WHERE user_id = principal.user.id` | 404 for non-owned IDs (never leak existence) | Read `itineraries`, `itinerary_items`, `itinerary_revisions` | **No** |
| 10 | Restart / Archive journey | `reset` (`engine.ts:642-643`) | `POST /api/v1/atelier/sessions` (new) / `DELETE /api/v1/itineraries/{id}` (soft archive) | None | `204 No Content` / fresh session | Ownership check for archive | 404 if not owner | Set `status = 'archived'` | **No** |

---

## 2. Trustworthy Travel Data Strategy (Phase E)

### 2.1 Geographic Scope & Pilot Targets
- **Initial Geography:** **Đà Lạt, Lâm Đồng, Việt Nam** (aligned with existing editorial content in `apps/web/src/lib/demo/destinations.ts:14-45` and `services/api/app/modules/catalog/seed.py:30-185`).
- **Pilot Dataset Target (PE-02):** **20–25 thoroughly verified real-world places** across balanced categories: scenic/nature (5–6), cultural/heritage (4–5), coffee & craft roasteries (4–5), local restaurants/markets (4–5), reference accommodation zones/stays (3–4).
- **Graduation MVP Target (Plan A):** **45–60 verified records** covering all Đà Lạt wards/valleys (Xuân Hương central, Cầu Đất tea hills, Tuyền Lâm lake, Lạc Dương pine hills).

### 2.2 Mandatory 6-Tier Authenticity Classification
Every place, attribute, and cost record MUST carry an explicit `authenticity_tier` enum (never collapsed into a single `verified: true` boolean):
1. `verified_fact` — Confirmed against primary official source or direct field/website verification within freshness window (e.g., Xuan Huong Lake coordinates, official museum hours).
2. `source_backed_stale_risk` — Backed by a cited external source (e.g., OSM or tourism portal), but dynamic attributes (hours/ticket fees) may drift without re-verification.
3. `curated_editorial` — Independently written ADORA Vietnamese editorial narrative, pacing guidance, or mood tags.
4. `illustrative_estimate` — Modeled VND cost assumptions (accommodation tier, local transport, meal ranges) clearly labeled *"Chi phí ước tính minh hoạ — không phải báo giá trực tiếp"*.
5. `simulated_operation` — Explicitly flagged demo-only placeholder (reserved only for dev/test seeds; excluded from curated production itineraries).
6. `unverified_unknown` — Missing or unconfirmed attribute (e.g., opening hours unknown; validator treats as flexible with an explicit caveat to the traveler).

### 2.3 Source Licensing & Compliance Policy (Verified 2026-11-24)

| Source Type | Persistence Permitted? | Attribution & Legal Constraints | ADORA Usage Role |
| --- | --- | --- | --- |
| **Google Maps / Places API** | **NO** for names, addresses, hours, ratings, reviews, photos (ToS prohibits caching/warehousing; `place_id` only indefinitely; lat/lng max 30 days; cannot display on non-Google map). | Strict proprietary Google Maps Platform Service Specific Terms. | **DO NOT scrape or persist.** Optional live external deep-link only (`https://www.google.com/maps/search/?api=1&query=...`) without warehousing Places content. |
| **OTA Platforms (Booking/Agoda/TripAdvisor)** | **NO** — scraping proprietary listings, rates, reviews, or photos violates ToS and copyright. | Prohibited. | **Strictly excluded.** |
| **OpenStreetMap (OSM)** | **YES** — copying, storing, caching, and indexing in PostGIS is explicitly allowed under ODbL. | Must display `© OpenStreetMap contributors` attribution; if exporting a derivative database publicly, ODbL share-alike applies (internal web app itinerary display is a Produced Work). | **Primary geographic & POI coordinate/name baseline** for Đà Lạt. |
| **Official Tourism Portals & Venue Websites** | **YES for factual metadata** (official names, addresses, published opening hours, public ticket fees) rewritten into structured fields; never copy copyrighted prose verbatim. | Store `source_url`, `retrieved_at`, `last_verified_at`. | **Primary verification source** for opening hours, entry fees, and operational existence. |
| **Licensed / Original Photography** | **YES** when license explicitly grants commercial/web reproduction & storage (e.g., CC0, CC-BY with credit, Unsplash/Pexels verified license, or author-owned photos). | Store `license_code`, `attribution_text`, `source_url` per `place_media` asset in cloud object storage. | Place cards and itinerary day visuals. |

### 2.4 Curation & Editorial Import Pipeline (No Partner Accounts Required)
1. **Discovery**: Export Đà Lạt POIs from OSM Overpass + cross-check official Lâm Đồng tourism directory.
2. **Verification**: Human curator confirms existence, WGS84 `(lon, lat)`, realistic visit duration (`min_minutes`, `max_minutes`), best time-of-day (`morning | noon | afternoon | evening`), opening hours, accessibility notes (`steep_walk`, `indoor_rain_safe`), and ticket fee range.
3. **Normalization & Deduplication**: Normalize Vietnamese diacritics + PostGIS proximity check (`ST_DWithin < 75m` + fuzzy name similarity) to block duplicate place rows.
4. **Structured Import**: Commit versioned curated YAML/JSON manifests (`data/curated/da-lat/places.json`) validated by Pydantic and imported idempotently via an admin-only CLI/endpoint (`POST /api/v1/admin/knowledge/import`, guarded by `require_admin` and logged to `adora.audit_logs`).
5. **Freshness Refresh**: `refresh_after_days` (e.g., 90 days for cafes/restaurants, 180 days for parks/lakes) automatically downgrades overdue `verified_fact` rows to `source_backed_stale_risk` until re-verified.

---

## 3. Database & Persistence Architecture (Phase H)

### 3.1 Existing Baseline (`0001_adora_baseline.sql`) vs. Proposed Revision `0002`

**Existing reusable tables in schema `adora` (DO NOT recreate or modify `0001_adora_baseline.sql`):**
- Identity: `users`, `user_roles`, `refresh_sessions`
- Catalog: `destinations`, `places` (PostGIS `location` + `attributes JSONB`), `place_media`, `service_offers`
- Itinerary & AI: `itineraries`, `itinerary_items`, `ai_generation_logs`
- Governance: `idempotency_requests`, `audit_logs`, `outbox_events`
- Deferred commercial tables (kept untouched): `partners`, `partner_memberships`, `inventory_slots`, `booking_quotes`, `booking_quote_items`, `bookings`, `booking_items`, `inventory_holds`, `payment_attempts`, `payment_events`, `vouchers`

**Gaps requiring sequential Alembic migration `0002_atelier_and_provenance.py`:**
1. **`adora.data_sources`**: Registry of citation sources (`id`, `source_type`, `name`, `base_url`, `license_code`, `attribution_text`, `created_at`).
2. **`adora.place_provenance`** (1:1 or N:1 with `adora.places`): `place_id`, `source_id`, `source_external_id`, `source_url`, `authenticity_tier` (6-tier CHECK constraint), `confidence_grade` (`A|B|C`), `retrieved_at`, `last_verified_at`, `refresh_after_days`, `commercial_availability_status` (`reference_only|editorial_estimate|live_partner_future`).
3. **Additive columns on `adora.place_media`**: `license_code`, `attribution_text`, `source_url`, `alt_text_vi` (nullable/defaulted for backwards compatibility).
4. **`adora.pricing_profiles`**: Destination-scoped deterministic VND reference tables (`destination_id`, `budget_tier`, `nightly_stay_vnd`, `daily_transport_vnd`, `daily_food_per_person_vnd`, `daily_activity_per_person_vnd`, `buffer_bps`, `effective_from`, `authenticity_tier`, `disclaimer_vi`).
5. **`adora.atelier_sessions`**: Conversational state (`id`, `user_id NULLABLE` for guest trial -> bound on login, `guest_token_hash NULLABLE`, `destination_id`, `phase`, `active_itinerary_id`, `preferences_json JSONB`, `skipped_keys JSONB`, `confirmed_inferences JSONB`, `refinements_json JSONB`, `free_notes JSONB`, `created_at`, `updated_at`, `expires_at`).
6. **`adora.atelier_messages`**: Ordered transcript (`id`, `session_id`, `seq_no`, `role`, `eyebrow`, `content`, `provenance` (`user-input|live-gemini|deterministic-atelier|unsupported-notice|fallback-notice`), `token_usage JSONB`, `created_at`).
7. **`adora.itinerary_revisions`**: Immutable revision snapshots (`id`, `itinerary_id`, `session_id`, `revision_no`, `trigger_kind`, `what_changed`, `why_changed`, `assumptions_changed JSONB`, `cost_breakdown_json JSONB`, `validation_report_json JSONB`, `items_snapshot_json JSONB`, `created_at`).
8. **Additive columns on `adora.itineraries`**: `traveler_count INT DEFAULT 2`, `budget_tier TEXT DEFAULT 'balanced'`, `pace_label TEXT`, `current_revision_no INT DEFAULT 1`, `provenance_tier TEXT DEFAULT 'illustrative_estimate'`.
9. **Additive columns on `adora.ai_generation_logs`**: `session_id UUID NULLABLE`, `prompt_version TEXT`, `input_tokens INT`, `output_tokens INT`, `estimated_cost_usd_micros BIGINT`.

### 3.2 Conceptual ERD

```mermaid
erDiagram
  users ||--o{ atelier_sessions : "owns (optional guest)"
  users ||--o{ itineraries : "owns saved"
  destinations ||--o{ places : "contains"
  destinations ||--o{ pricing_profiles : "reference VND"
  places ||--o{ place_media : "has media"
  places ||--o{ place_provenance : "verified by"
  data_sources ||--o{ place_provenance : "cites"
  atelier_sessions ||--o{ atelier_messages : "transcript"
  atelier_sessions }o--o| itineraries : "active draft"
  itineraries ||--o{ itinerary_items : "ordered stops"
  places ||--o{ itinerary_items : "grounds place_id"
  itineraries ||--o{ itinerary_revisions : "version history"
  itineraries ||--o{ ai_generation_logs : "audit & tokens"
  atelier_sessions ||--o{ ai_generation_logs : "tracks usage"
```

### 3.3 Ownership, Indexes, Privacy & Transaction Boundaries
- **Ownership**: Every authenticated read/write on `atelier_sessions` and `itineraries` enforces `user_id == principal.user.id` (or matching SHA-256 `guest_token_hash` for unbound guest sessions before login).
- **Key Indexes**: `(session_id, seq_no)` unique on `atelier_messages`; `(itinerary_id, revision_no)` unique on `itinerary_revisions`; `(user_id, updated_at DESC)` on `atelier_sessions`; existing `ix_places_location_gist` and `ix_places_destination_category` on `places`.
- **Sensitive Data Classification**: `users.email`/`password_hash` = Restricted PII (never sent to Gemini); `atelier_messages.content` & `free_notes` = User-generated content (may contain accidental PII -> scrub/warn before prompting; purge guest sessions after 14 days via scheduled job; support user-initiated delete/archive).
- **Transaction Boundary**: Never hold a PostgreSQL transaction open across an external Gemini HTTP call! Pattern: (1) Short DB read txn -> load session + candidate places; (2) Release DB connection -> call Gemini API + run deterministic validator & pricing; (3) Short atomic DB write txn -> insert `ai_generation_logs`, update `atelier_sessions`, insert `atelier_messages`, `itineraries`, `itinerary_items`, `itinerary_revisions`, and `idempotency_requests` together.

---

## 4. Proposed API Contract (Phase I)

All endpoints live under `/api/v1` and will be exported to `packages/api-client/src/schema.d.ts` via `pnpm api:generate`.

| Method & Path | Auth | Idempotency | Rate Limit | Module | Purpose |
| --- | --- | --- | --- | --- | --- |
| `POST /api/v1/atelier/sessions` | Optional JWT (issues `X-Atelier-Guest-Token` if guest) | Optional | `ai_session_create` (20/hr/IP) | `atelier` | Start a new Atelier conversation |
| `GET /api/v1/atelier/sessions/{session_id}` | JWT owner or Guest token | Read | Standard | `atelier` | Hydrate conversation, preferences & latest journey |
| `POST /api/v1/atelier/sessions/{session_id}/turns` | JWT owner or Guest token | `Idempotency-Key` header | `ai_turn` (15/min/user) | `atelier` | Submit structured choice, skip, or Vietnamese free-text |
| `PATCH /api/v1/atelier/sessions/{session_id}/preferences` | JWT owner or Guest token | Safe overwrite | Standard | `atelier` | Confirm inference or override preference fact |
| `POST /api/v1/atelier/sessions/{session_id}/generate` | JWT owner or Guest token | `Idempotency-Key` header | `ai_generate` (6/10min/user) | `atelier` | Generate grounded, validated itinerary + VND breakdown |
| `POST /api/v1/atelier/sessions/{session_id}/refine` | JWT owner or Guest token | `Idempotency-Key` header | `ai_refine` (10/10min/user) | `atelier` | Refine itinerary via chip or Vietnamese natural language |
| `POST /api/v1/itineraries/{itinerary_id}/save` | **Required JWT** | Idempotent | Standard | `atelier` | Bind guest/draft itinerary to user account (`status=active`) |
| `GET /api/v1/itineraries` | **Required JWT** | Read | Standard | `atelier` | List caller's saved journeys |
| `GET /api/v1/itineraries/{itinerary_id}` | **Required JWT (owner)** | Read | Standard | `atelier` | Fetch saved journey + latest revision |
| `GET /api/v1/itineraries/{itinerary_id}/revisions` | **Required JWT (owner)** | Read | Standard | `atelier` | Fetch immutable revision history |
| `DELETE /api/v1/itineraries/{itinerary_id}` | **Required JWT (owner)** | Idempotent | Standard | `atelier` | Archive saved journey |
| `GET /api/v1/destinations/{slug}/places` | Public | Read | Standard | `knowledge` | List curated places with provenance badges & attribution |
| `POST /api/v1/admin/knowledge/import` | **Required Admin JWT** | Idempotent by natural key | Admin | `knowledge` | Import/update curated place JSON with audit log |

*(Streaming consideration: For MVP Plan B/C, standard JSON responses with a well-designed Atelier skeleton/status step indicator are simpler, easier to validate atomically, and compatible with every hosting proxy. Optional SSE `text/event-stream` status progress events `["extracting", "retrieving", "composing", "validating", "complete"]` can be added on `/generate` and `/refine` in Plan A without sending unvalidated partial JSON to the UI.)*

### 4.1 Representative Proposed JSON Contracts *(Conceptual Proposals — Not Live Runtime Output)*

#### A. Vietnamese Intent Extraction & Provenance (`POST /turns` response excerpt)
```json
{
  "session_id": "2c8d0f4e-7c3e-4b3b-9b1f-54a7a8b8c9d0",
  "phase": "interpretation",
  "preferences": [
    { "key": "intention", "label": "Cảm hứng & nhịp đi", "value": "Bình yên & thiên nhiên · Cà phê & văn hoá bản địa", "provenance": "confirmed" },
    { "key": "companions", "label": "Người đồng hành", "value": "Hai người (2 khách)", "provenance": "inferred", "rationale": "Suy luận từ cụm 'đi cùng người yêu' trong ghi chú" },
    { "key": "destination", "label": "Điểm đến", "value": "Đà Lạt", "provenance": "confirmed" },
    { "key": "duration", "label": "Thời lượng", "value": "3 ngày đi chậm", "provenance": "confirmed" },
    { "key": "budget", "label": "Khung ngân sách", "value": null, "provenance": "missing", "rationale": "Chưa nêu rõ — mặc định Cân bằng khi ước tính" }
  ],
  "messages": [
    { "id": 4, "role": "assistant", "eyebrow": "ADORA Atelier · Gemini AI", "text": "Mình đã ghi nhận mong muốn đi 3 ngày chậm ở Đà Lạt cho 2 người, ưu tiên rừng thông và cà phê thủ công.", "provenance": "live-gemini" }
  ]
}
```

#### B. Generated Grounded Itinerary & Deterministic VND Breakdown (`POST /generate` response excerpt)
```json
{
  "itinerary_id": "9f1a4d62-1f0b-4e15-9901-01c8b4e3a210",
  "revision_no": 1,
  "phase": "reveal",
  "journey": {
    "title": "Đà Lạt — Ba ngày chậm giữa thông và cà phê cao nguyên",
    "destination_name": "Đà Lạt",
    "duration_days": 3,
    "provenance": "ai-grounded-curated-catalog",
    "days": [
      {
        "day": 1,
        "title": "Làm quen nhịp sương sớm",
        "activities": [
          {
            "id": "rev1-d1-0",
            "place_id": "d84c9c33-1b01-5f44-8a2b-81e56790ab12",
            "period_label": "Sáng",
            "time_window": "07:30 – 09:30",
            "title": "Dạo bộ ven Hồ Xuân Hương",
            "estimated_duration_minutes": 120,
            "transfer_note": "Ước tính ~10–15 phút nội ô (khoảng cách chim bay 2.1 km)",
            "authenticity_tier": "verified_fact",
            "source_attribution": "© OpenStreetMap contributors · Cổng TTĐT Lâm Đồng"
          }
        ]
      }
    ],
    "cost": {
      "currency": "VND",
      "provenance": "illustrative-estimate",
      "disclaimer": "Chi phí ước tính minh hoạ — không phải báo giá trực tiếp từ đối tác.",
      "traveler_count": 2,
      "items": [
        { "category": "accommodation", "label": "Lưu trú (2 đêm · 1 phòng)", "amount_vnd": 2700000, "assumption": "Boutique stay yên tĩnh (giả định tham khảo)" },
        { "category": "transport", "label": "Di chuyển nội vùng (3 ngày)", "amount_vnd": 1140000, "assumption": "Taxi nội vùng / thuê xe chủ động" },
        { "category": "activities", "label": "Trải nghiệm & phí tham quan", "amount_vnd": 1440000, "assumption": "Tham quan chọn lọc theo 7 điểm dừng" },
        { "category": "food", "label": "Ẩm thực & cà phê cao nguyên", "amount_vnd": 2520000, "assumption": "Cà phê pha chậm & bữa ăn địa phương" },
        { "category": "buffer", "label": "Khoản dự phòng (~8%)", "amount_vnd": 620000, "assumption": "Dự phòng thời tiết và phát sinh" }
      ],
      "total_vnd": 8420000,
      "per_person_vnd": 4210000,
      "uncertainty_range": "±15–20% tuỳ mùa cao điểm và hạng lưu trú thực tế"
    }
  },
  "validation_report": {
    "status": "passed",
    "repair_attempts": 0,
    "warnings": ["Giờ mở cửa một số quán cà phê có thể thay đổi theo mùa; vui lòng kiểm tra trước khi di chuyển."]
  }
}
```

#### C. Validation Failure / Gemini Unavailable (`422` & `503` error envelopes)
```json
// 422 Unprocessable Entity (deterministic constraint conflict)
{
  "error": {
    "code": "ITINERARY_CONSTRAINT_UNSATISFIED",
    "message": "Ngân sách 1.500.000 VND không đủ cho 3 ngày 2 đêm cho 4 khách theo khung tham khảo tối thiểu.",
    "suggested_actions": ["Chuyển sang 2 ngày 1 đêm", "Điều chỉnh ngân sách lên mức Tinh gọn (~5.500.000 VND)"]
  }
}
```
```json
// 503 Service Unavailable (Gemini quota / upstream outage)
{
  "error": {
    "code": "AI_PROVIDER_UNAVAILABLE",
    "message": "Dịch vụ trí tuệ nhân tạo ADORA đang quá tải hoặc tạm gián đoạn. Các lựa chọn của bạn đã được lưu an toàn.",
    "retry_after_seconds": 15,
    "fallback_available": true
  }
}
```

### 4.2 Frontend Resilience & UX States
- **Loading & Cancellation**: `AbortController` tied to component unmount / user "Huỷ" action; disables duplicate submits while in-flight and attaches a stable UUID `Idempotency-Key` per logical turn.
- **Timeout / 503 / 429**: Preserves the user's draft and confirmed preferences intact; renders an explicit retry CTA and (if the user opts in) clearly marks any fallback preview as deterministic rather than live Gemini.
- **Saved vs. Unsaved State**: Displays subtle badge (`Bản nháp phiên làm việc` vs. `Đã lưu vào tài khoản`) in the Atelier canvas header.
