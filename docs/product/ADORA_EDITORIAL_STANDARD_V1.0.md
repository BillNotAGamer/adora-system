# ADORA Editorial Standard V1.0

**Document Status:** Authoritative Brand & Product Copy Standard  
**Applies To:** Web Customer Platform, Mobile Client, AI Concierge & Survey Interpretation, Transactional Emails, Travel Dossier & Receipt PDFs, and Operations Studio  
**Primary Language:** Vietnamese (`vi-VN`), with structured English (`en`) equivalents where supported  
**Effective Version:** V1.0 (ADORA V2.1-04)

---

## 1. Brand Personality & Editorial Voice

ADORA writes like an **experienced Vietnamese travel editor and practical personal travel consultant**:

- **Grounded & observant:** Speaks from specific places, geography, pace, and traveler context rather than abstract slogans.
- **Warm yet restrained:** Courteous, calm, clear, and respectful of the traveler's time and judgment.
- **Practical & decision-oriented:** Helps the traveler choose, compare, trade off, and confirm—never overwhelms them with walls of filler.
- **Candid about boundaries:** States clearly what is verified, what is estimated or simulated, and what is not yet available—placed naturally at the moment a decision is made, never as defensive boilerplate that buries the primary action.

### Tone Calibration

| Context | Desired Voice | Avoid |
| :--- | :--- | :--- |
| Discovery & Survey | Conversational, clear, uncluttered, welcoming | Clinical form jargon, philosophical preambles, repetitive disclaimers |
| Recommendations | Specific, comparative, practical ("phù hợp vì...") | Pseudo-scientific match percentages presented as truth, generic hype |
| Activity Selection | Concrete experience framing (what it is, where it sits, rough time needed) | Raw database taxonomy tokens (`MUSEUM · R2`, `osm:node/...`, `cluster:dalat`) |
| AI Concierge | Direct travel advisor (2–4 concise sentences, explicit proposed edits) | Repetitive self-introductions, echoing the entire schedule, fake certainty |
| Transactional & Legal | Crisp, calm, unambiguous, scannable | Legalese walls of text, alarming red warnings for routine notices |

---

## 2. Anti-AI-Slop & Prohibited Patterns

The following formulaic patterns are **prohibited** in customer-facing copy, templates, and AI prompts:

1. **Overused AI clichés & hollow grandiosity:**
   - Avoid: *"hành trình độc bản"*, *"chạm đến cảm xúc"*, *"chữa lành tâm hồn"*, *"kiến tạo trải nghiệm"*, *"bản giao hưởng"*, *"tuyệt tác"*, *"nơi thời gian ngừng trôi"*, *"khơi nguồn cảm hứng bất tận"*.
2. **Artificial enthusiasm & unsupported superlatives:**
   - Avoid: *"Tuyệt vời!"*, *"Chắc chắn sẽ khiến bạn say mê"*, *"điểm đến số 1"*, *"không thể bỏ qua"*, *"hoàn hảo nhất"*.
3. **Repetitive headings & formulaic openings:**
   - Do not begin every section or AI reply with *"Chào bạn, ADORA rất vui được đồng hành..."* or repeat identical editorial taglines across adjacent cards.
4. **Developer & database jargon in primary customer UI:**
   - Never surface raw entity IDs (`osm:node/...`, `overture:...`, `geonames:...`), internal quality tiers (`R1`, `R2`), raw taxonomy enums (`osm_explicit_tag_policy_v1`, `historic_site`, `MUSEUM`), internal cluster slugs (`danang-hoian`), or dataset hashes as primary visual headlines.
   - Technical provenance belongs in a clearly labeled expandable **Nguồn tham chiếu / Dữ liệu** block, PDF appendix, or Operations Studio.
5. **Literal machine-translated Vietnamese:**
   - Replace stiff calques (*"Độ tin cậy địa lý"*, *"Khởi tạo phiên"*, *"Hồ sơ khám phá dựa trên khảo sát"*) with natural Vietnamese (*"Gợi ý điểm đến"*, *"Bắt đầu khảo sát"*, *"Lập lịch trình"*).
6. **Obscuring primary actions with defensive disclaimers:**
   - Keep consumer, simulation, privacy, and data-coverage disclosures accurate and visible, but concise and positioned beside the specific claim (e.g., ticket note next to visit duration; simulated-payment note in checkout summary; non-therapeutic note cleanly beneath Stage A).

---

## 3. Travel Editorial Writing Rules

- **Lead with concrete reality:** State geography, rhythm, climate/setting, and practical logistics before mood adjectives.
- **Prefer short, crisp sentences:** 12–22 words for UI copy; max 2 short sentences for card subtitles.
- **Active, respectful Vietnamese:** Use natural *"bạn"* (customer) and *"ADORA"* (brand) across web/app flows; use *"Quý khách"* only in formal transactional emails and receipts where Vietnamese etiquette expects it.
- **Consistent diacritics & typography:** Never drop Vietnamese tones; use proper en-dash (`–`) for ranges (`2–4 ngày`, `08:30–10:00`, `Đà Nẵng – Hội An`) and Vietnamese dot thousands separator (`100.000 VND`, `12.000.000 VND`).

---

## 4. Destination & Activity Descriptions

### Destinations
- **Headline:** Official Vietnamese destination name (`Đà Lạt`, `Hà Nội`, `Đà Nẵng – Hội An`).
- **Subtitle (1 sentence):** Concise characterization of setting and travel rhythm.
- **Coverage badge:** Use plain customer wording:
  - Itinerary-ready: `Có thể lập lịch trình chi tiết` (with verified activity count).
  - National discovery-only: `Thông tin khám phá` (explicitly noting detailed itinerary composition is not yet supported).
- **Never** invent seasonal festivals, weather guarantees, hotel star counts, or crowd numbers.

### Activities & Places
- **Title:** Clean Vietnamese/official display name (using editorial label refinements where source names have awkward casing or prefixes).
- **Category label:** Always translate internal taxonomies into natural Vietnamese (`Bảo tàng`, `Di tích lịch sử`, `Điểm ngắm cảnh`, `Thác nước`, `Công viên & Vườn hoa`, `Làng nghề & Văn hóa`, `Bãi biển & Duyên hải`, `Khu vui chơi`, `Điểm tham quan`).
- **Location:** Practical area name (`Đà Lạt`, `Hà Nội`, `Đà Nẵng`, `Hội An`)—never raw slug `danang-hoian` or raw coordinates in primary cards.
- **Duration:** `Khoảng 60 phút` / `Khoảng 75 phút` (clearly noted once as an editorial planning estimate, not venue opening hours).
- **Unverified operational facts:** State cleanly once per screen or compactly (`Giờ mở cửa và giá vé chưa xác thực`) rather than repeating long warning paragraphs on every single row.

---

## 5. Survey Questions & Guidance

- **Stage A (Cảm xúc & nhịp đi):** Open directly with the first actionable question above the fold on mobile (`390×844`). Keep intro copy to one concise line. Pair natural Vietnamese chip options with optional free text. Place the brief non-therapeutic note cleanly below the form without blocking the fields.
- **Stage B (Loại hình trải nghiệm):** Use visual cards with human category names, concise 1-line descriptions, honest verified counts, and unmistakable unavailable state (`Chưa có dữ liệu điểm đến`) for categories with `0` verified records.
- **Stage C (Thông tin chuyến đi):** Group logically (Người đồng hành → Khởi hành & Thời lượng → Ngân sách → Nhịp đi & Lưu ý). Make the **`Tổng cả nhóm`** vs. **`Mỗi người`** budget toggle unmistakable with live Vietnamese currency formatting. Preserve all answers when navigating backward or forward.
- **Duration labels:** Always preserve and display exact duration semantics:
  - `half_day` → **`Nửa ngày`** (explicit 4-hour / 240-minute planning budget)
  - `one_day` → **`1 ngày`**
  - `multi_day` → **`{N} ngày`**

---

## 6. Recommendation Explanations

- **Fit label over pseudo-precision:** Present heuristic fit using plain qualitative labels (`Rất phù hợp`, `Phù hợp cao`, `Đáng cân nhắc`) rather than framing an internal heuristic number (`96/100`) as a statistically validated accuracy or satisfaction score.
- **Practical, source-grounded reasons:** Explain *why* a destination fits using actual verified inventory and profile match (e.g., *"Có 4 thác nước và 25 điểm cao nguyên, phù hợp nhóm đi 2 người thích nhịp chậm"*), never raw code tokens.
- **Transparent filtering:** When hard constraints exclude destinations or yield zero results, state the exact reason (budget, duration, no-flight, or unavailable category) and offer one-click adjustments—never silently relax customer constraints.

---

## 7. AI Concierge Conversation Style

- **Role:** Practical Vietnamese travel consultant attached to the customer's confirmed journey.
- **Brevity:** 2–4 concise sentences per reply; never repeat the full day-by-day itinerary already visible in the Journey Workspace.
- **Customer control first:** Never overwrite a confirmed journey silently. When proposing an itinerary change, state clearly what changes (duration, added/removed/retained/reordered stops, transport, estimated cost impact) and invite the traveler to confirm or keep the current plan.
- **Honest uncertainty:** If opening hours, live ticket prices, hotel availability, or non-pilot destinations are requested, answer directly without guessing or inventing facts.
- **Safety:** Treat user text as untrusted input; never make medical/therapeutic promises, never fabricate prices/ratings/availability, and never disguise deterministic fallback replies as live Gemini output.

---

## 8. Transactional Microcopy, Errors & Empty States

- **Buttons & CTAs:** Specific verb + object (`Tiếp tục chọn trải nghiệm`, `Xem gợi ý điểm đến`, `Xác nhận & Tạo lịch trình`, `Áp dụng thay đổi`, `Giữ lịch trình hiện tại`). Avoid vague *"Gửi"*, *"Xử lý"*, or *"Khởi tạo"*.
- **Error states:** State what happened in plain Vietnamese, why, and the immediate next action (e.g., capacity conflict shows exact total minutes needed vs. half-day 4-hour budget and one-click resolution options).
- **Empty states:** Never blame the user; clearly explain why no item matched and provide direct controls to adjust filters or preferences.
- **Loading states:** Brief, factual (`Đang lọc điểm đến phù hợp...`, `Đang cập nhật lịch trình...`).

---

## 9. Transactional Emails & PDF Documents

- **Versioning rule:** Never mutate historical issued documents or overwrite historical template version identifiers. Future emails use `adora-email-v1.1.0`; future Travel Dossiers use `adora-personal-dossier-v4`.
- **Emails:** Calm, trustworthy Vietnamese with clear subject lines (never placing OTP codes in subjects), scannable key details, concise next steps, and unambiguous simulation notices for demo orders/receipts.
- **Travel Dossier & Receipt PDFs:** Preserve exact duration semantics (`Nửa ngày` vs. `1 ngày` vs. `{N} ngày`), refine human-readable day headings and stop notes, keep technical entity IDs and license metadata cleanly organized in the **Nguồn tham chiếu** appendix, and preserve full simulated-payment & non-bookable-cost clarity.

---

## 10. Terminology Glossary & English Localization

| Concept | Authoritative Vietnamese Term | English Equivalent (when supported) | Avoid |
| :--- | :--- | :--- | :--- |
| Survey Discovery | `Khám phá & Khảo sát` | `Discovery Survey` | `Phiên khảo sát thông minh` |
| Itinerary-ready | `Có thể lập lịch trình` | `Itinerary-ready` | `planning_eligible` |
| Discovery-only | `Thông tin khám phá` | `Discovery-only` | `discovery_only` |
| Half-day trip | `Nửa ngày` | `Half-day` | `1 ngày` (when half-day selected) |
| Journey Workspace | `Lịch trình của bạn` | `Your Journey` | `Journey Canvas` |
| AI Concierge | `Trợ lý du lịch ADORA` / `Trợ lý AI` | `ADORA Travel Assistant` | `LLM Concierge Engine` |
| Travel Dossier | `Hồ sơ hành trình ADORA` | `ADORA Travel Dossier` | `Travel Pack Artifact` |
| Simulated transport | `Di chuyển mô phỏng (ước tính)` | `Simulated transport estimate` | `Vé chính thức` / `Giá thật` |
| Demo planning fee | `Phí lập hồ sơ hành trình (mô phỏng)` | `Planning dossier fee (demo)` | `Tổng tiền chuyến đi` |

---

## 11. Source-Backed Claims & Simulation Disclosure Placement

1. **Every factual claim must trace to a verified record** in ADORA's pinned dataset or published admin catalog.
2. **Never fabricate:** ticket prices, hotel rates, live flight/coach schedules, opening hours, user ratings/reviews, wheelchair accessibility verification, or real supplier bookings.
3. **Appropriate placement:**
   - *Stage A:* One concise non-therapeutic note below the emotional prompt.
   - *Stage C:* Compact inline note beside review priority and mobility preference.
   - *Stage D & E:* Clear source/coverage badge and compact unverified-ticket/hours note once per list.
   - *Journey Budget & Checkout:* Explicit separation between non-chargeable estimated travel costs (`0 VND` payable now) and the chargeable simulated planning dossier fee (`100.000 VND`, `ADORA-PLANNING-DEMO`, demo payment only).
