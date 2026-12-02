# Nghiên Cứu Tình Huống Kỹ Thuật & Kiến Trúc Sản Phẩm ADORA V2 (V1 → `v2.0.0-internal.1`)

**Tài liệu:** Case Study Kiến Trúc Hệ Thống & Sản Phẩm Thương Mại Số ADORA  
**Phiên bản:** Đóng phát hành nội bộ ADORA V2 (`v2.0.0-internal.1`, nhánh `feature/adora-v2-commercial-product`)  
**Phạm vi trung thực:** Nền tảng du lịch tương tác đầy đủ (Khách hàng + AI Concierge Gemini đã xác thực sống ở V2-05C và tắt mặc định ở phát hành + Operations Studio/CMS + Hồ sơ Travel Dossier PDF) vận hành thực tế trên FastAPI + PostgreSQL `17.5`/PostGIS `3.5.2` + Redis `7.4.12` + Next.js `16.4.6`, giữ ranh giới mô phỏng minh bạch cho thanh toán demo (`isolated-demo-payment-v1`), email cục bộ (`local_sink`), vận chuyển mô phỏng và tham chiếu khu vực lưu trú biên tập.

---

## 1. Bối cảnh & Bài toán Sản phẩm

ADORA phát triển từ một trải nghiệm biên tập điện ảnh (V1) kèm kho dữ liệu địa lý Việt Nam đã đối chiếu nguồn:
- **Phạm vi khám phá quốc gia:** `34` đơn vị hành chính cấp tỉnh, `170` thực thể tham chiếu khám phá gồm `44` điểm neo đô thị/khu vực (`PPLA`/`PPLA2`) và `126` điểm tham quan/di sản đơn lẻ (chỉ ở mức khám phá có nguồn, **không** tự bịa lịch trình ngày hay giá vé).
- **Phạm vi ghép lịch trình chi tiết:** Giới hạn trung thực trên **3 cụm thí điểm** với `407` hoạt động đủ điều kiện (Hà Nội `215`, Đà Nẵng – Hội An `138`, Đà Lạt `54`).

Lộ trình V2 giải quyết **4 bài toán kỹ thuật cốt lõi**:

1. **Giảm thiểu Rủi ro Ảo giác AI bằng Kiến trúc Đối chiếu Công cụ (Tool-Grounded AI & Guardrails):** Mô hình ngôn ngữ lớn (`gemini-3.5-flash-lite`) vốn mang tính xác suất nên không thể tuyên bố "tuyệt đối không ảo giác". Thay vào đó, ADORA buộc mọi truy vấn điểm đến, phương tiện, lịch trình và ngân sách đi qua các công cụ backend định danh sẵn (`ConciergeToolRegistry`), áp dụng hậu kiểm đối chiếu câu chữ (`narrative_guard.py`), làm rõ ngày tương đối theo múi giờ Việt Nam, công bố rõ phạm vi chưa hỗ trợ, và chỉ truyền `17` trường đã tối giản/ẩn danh PII trong giới hạn ngân sách cấp phép ngoài Git.
2. **Đồng bộ Hai chiều Hội thoại AI ↔ Không gian Hành trình (Bidirectional Sync):** Khách hàng trò chuyện tiếng Việt tự nhiên với Gemini trực tiếp, chuyển vào Personal Journey Workspace để đổi phương tiện, xoá/thay thế hoạt động, đổi nhịp độ (`expected_revision` optimistic locking), rồi quay lại **cùng hội thoại Gemini đó** để AI nhận trạng thái mới nhất (bao gồm cảnh báo chuyến về qua đêm và tổng thời lượng thực tế).
3. **Vận hành Trực tiếp có Kiểm soát (Live CMS & Governance):** Nhân sự biên tập và quản trị xử lý nội dung, ảnh bản quyền, mẫu vận chuyển, khu vực lưu trú, và công tắc ngắt khẩn cấp AI ngay trong Operations Studio với quy trình duyệt 2 bước tách biệt tác giả/người duyệt, xuất bản tức thì sang các tiến trình API cùng chia sẻ PostgreSQL mà **không làm thay đổi bất kỳ đơn hàng `paid_demo` hay hồ sơ Travel Dossier PDF nào đã chốt**.
4. **An toàn Bảo mật, Ổn định Hiển thị & Khả năng Phục hồi Dữ liệu (Security, Visual Stability & Recovery):** Phân tách hoàn toàn phiên/JWT Khách hàng vs Quản trị, xác minh đồng thời cả ma trận RBAC đọc (`196/196`) lẫn ma trận RBAC ghi/thay đổi nhạy cảm (`38/38`), xử lý triệt để dịch chuyển bố cục (`CLS ≤ 0.00032` trên mọi tuyến kiểm thử), và kiểm chứng phục hồi `pg_dump`/`pg_restore` trên cơ sở dữ liệu có dữ liệu nghiệp vụ thực tế kèm máy chủ FastAPI đọc lại PDF trùng khớp từng byte.

---

## 2. Kiến trúc Tổng thể ADORA V2

```mermaid
flowchart LR
  subgraph Client["Tầng Trải Nghiệm (Next.js 16.4.6 · 64 Routes · Node v24.19.0)"]
    CUI["Khách hàng: / · /destinations · /journey · /account · /checkout"]
    AUI["Quản trị: /admin/login · /admin/* (Operations Studio)"]
    BFF["Next.js Route Handlers (BFF)\nHttpOnly Cookies · Origin Check · Allowlist"]
  end

  subgraph API["FastAPI Modular Monolith (114 tệp Python · 10 mô-đun nghiệp vụ · Python 3.12.3)"]
    ID["identity & account\nArgon2id · JWT Scope Separation · Local Email Sink"]
    CC["concierge & demo_planning & atelier\nLive Gemini 3.5 Flash-Lite · Native Tools · Optimistic Lock"]
    CM["service_commerce & catalog & partner & geospatial\nHMAC Quote · Idempotency · Chromium PDF"]
    AD["admin\n4-Role RBAC · 2-Step CMS · AI Telemetry & Kill-Switch · Audit Log"]
    WM["PostgreSQL Watermark & Multi-File Dataset Guard\nCross-Worker Read-After-Write Consistency"]
  end

  subgraph Data["Tầng Lưu Trữ & Hạ Tầng (Docker Engine 29.0.1)"]
    PG[("PostgreSQL 17.5 + PostGIS 3.5.2\nAlembic 0007 (47 bảng · 505 cột)")]
    RD[("Redis 7.4.12\nFail-Closed Rate Limiter")]
    FS["External Workspace, Media Store & AI Ledger\n(Ngoài Git · SHA-256 Pinned)"]
  end

  CUI --> BFF
  AUI --> BFF
  BFF --> ID & CC & CM & AD
  CC --> WM
  AD --> WM
  ID & CC & CM & AD --> PG
  ID & CC & CM --> RD
  CC & AD & CM --> FS
```

### Các Quyết định Kiến trúc & Cứng hoá Thực tế

1. **Phân tách Phiên BFF, Kiểm soát Quyền Đọc/Ghi & Đồng thời PostgreSQL Thực tế (V2-03 → `v2.0.0-internal.1`):**
   - Cookie khách hàng (`adora_access` / `adora_refresh`) và quản trị (`adora_admin_access` / `adora_admin_refresh`) tách biệt về tên, đường dẫn và JWT `scope` (`customer` vs `admin`).
   - Phân biệt rõ hai lớp xác minh: ma trận **read-endpoint RBAC** `196/196` (V2-05) và ma trận **mutation RBAC** `38/38` (V2-05C `test_v2_05c_admin_mutation_authorization_matrix`), được siết chặt thêm ở bước Đóng Phát hành theo nguyên tắc đặc quyền tối thiểu: vai trò `customer_support` chỉ giữ quyền tra cứu (`customers.read`) và hỗ trợ thu hồi phiên (`sessions.revoke`), **bị từ chối quyền khoá/mở tài khoản khách hàng (`customers.manage`, mã `403`)** ở cả API trực tiếp, API sửa vai trò và giao diện `/admin/customers` (chỉ dành cho `super_admin` và `operations_manager`).
   - Kiểm thử đồng thời đa giao dịch thực tế trên PostgreSQL (`asyncio.gather` qua các kết nối HTTP/DB độc lập) phát hiện và khắc phục triệt để 3 điểm tranh chấp: (a) khoá tư vấn theo giao dịch `pg_advisory_xact_lock(72041002)` đặt trước khoá hàng `users` nhằm loại bỏ deadlock khoá chéo khi 2 `super_admin` đồng thời hạ/khoá nhau (cho kết quả `[200, 409]`, luôn bảo toàn `>= 1` `super_admin` hoạt động); (b) khoá `pg_advisory_xact_lock(72041001)` chống xung đột phiên bản xuất bản CMS đồng thời (`[201, 409]`, không phát sinh `500`); và (c) siết kiểm tra lạc quan `expected_updated_at` từ sai số 1 giây xuống so khớp chính xác đến microsecond UTC kèm `updated_at` đơn điệu (`409` ngay cả khi ghi đè cách nhau dưới 1 giây).

2. **Tính Nhất quán Đa Tiến trình qua PostgreSQL Watermark (Phạm vi Trung thực):**
   - Một truy vấn `_WATERMARK_QUERY` duy nhất trên PostgreSQL đồng bộ tức thì phiên bản xuất bản CMS, media, vận chuyển, lưu trú, cấu hình AI và kill-switch giữa nhiều tiến trình FastAPI cùng kết nối về PostgreSQL chính (đã kiểm chứng trên 2 tiến trình uvicorn độc lập ở cả V2-05 và V2-05C).
   - **Giới hạn phân tán cần lưu ý cho Production:** Cơ chế này đảm bảo read-after-write consistency giữa các worker dùng chung PostgreSQL primary; ở môi trường đa máy chủ thực tế, tệp nhị phân ảnh CMS (`ADORA_ADMIN_MEDIA_DIR`) cần lưu trên object storage hoặc hệ thống tệp dùng chung và sao lưu đồng bộ cùng PostgreSQL.

3. **Tối ưu Hiệu năng kèm Bảo toàn Toàn vẹn Bộ đệm Tập dữ liệu & Build Không phụ thuộc Mạng ngoài (V2-05 → `v2.0.0-internal.1`):**
   - Trong kiểm toán V2-05C, bộ đệm `get_cached_knowledge()` được nâng cấp lên dấu vân tay siêu dữ liệu tệp `(mtime_ns, ctime_ns, size, ino)` trên **toàn bộ 5 tệp ghim** (`manifests/batch.json`, `curated/entities.json`, `curated/review-queue.json`, `normalized/records.json`, và `parent/manifests/batch.json`) cùng `2` tệp `data/demo05/discovery*.json`, bọc khoá luồng `RLock`.
   - Cơ chế dấu vân tay OS `stat` đóng vai trò lớp phát hiện thay đổi siêu dữ liệu nhanh (không tính lại toàn bộ SHA-256 trên mỗi yêu cầu bộ đệm ấm); ngay khi bất kỳ tệp nền nào thay đổi siêu dữ liệu, bộ đệm bị vô hiệu và nạp lại có đối chiếu SHA-256 đầy đủ theo cơ chế fail-closed (`503`). Độ trễ bộ đệm ấm đạt **`0.19 ms`** so với **`106.67 ms`** nạp lạnh (`561,4×`), đồng thời bản đóng phát hành tự lưu trữ nội bộ 10 tệp phông `.woff2` (`Be Vietnam Pro` & `Playfair Display`, `183 KB`) để `next build` hoàn toàn độc lập với mạng ngoài/proxy.

4. **Ổn định Hiển thị & Loại bỏ Dịch chuyển Bố cục — CLS Elimination (V2-05C):**
   - V2-05 ghi nhận CLS cao ở `/destinations/da-lat` (`1.1351`) và `/journey?destination=dalat` (`0.8955`) do fallback `<Suspense>` ngắn làm chân trang nhảy xuống sau khi nạp dữ liệu client.
   - V2-05C thay bằng skeleton khớp cấu trúc (`DestinationDetailSkeleton`, `JourneyWorkspaceSkeleton`) và đặt `min-height: 100dvh` cho vùng nội dung chính. Kết quả đo mới trên **5 lần nạp lạnh** (tắt cache, ngữ cảnh trình duyệt sạch):
     - `/destinations/da-lat`: CLS giảm từ **`1.1351` → `0.0000`** (5/5 lần lạnh; JS lạnh `347.8 KB`, JS ấm `0 KB`).
     - `/journey?destination=dalat`: CLS giảm từ **`0.8955` → `0.0000`** (5/5 lần lạnh; JS lạnh `360.1 KB`, JS ấm `0 KB`).
     - Mobile `390×844` lạnh: CLS `0.0000`, `0 px` tràn ngang; mạng giới hạn Fast 3G/4G lạnh: CLS `0.00014` (ngưỡng mục tiêu `≤ 0.1`).

5. **Phục hồi Cơ sở Dữ liệu có Dữ liệu Nghiệp vụ Thực tế (V2-05C):**
   - Sau khi kịch bản sống A & B tạo đủ dữ liệu trên toàn bộ 15 nhóm bảng nghiệp vụ (`users=7`, `staff_role_assignments=4`, `atelier_sessions=20`, `atelier_messages=16`, `cms_editorial_entries=4`, `cms_catalog_publications=4`, `service_orders=1 paid_demo`, `service_payment_events=1`, `service_order_journeys=1`, `audit_logs=55`, `admin_ai_telemetry=8` trong đó `7` bản ghi `live-ai`), bản sao lưu `pg_dump -Fc` (`333,127 bytes`, `479 ms`) được phục hồi (`pg_restore`, `965 ms`, exit `0`) sang cơ sở dữ liệu độc lập `adora_pe01_v205c_restore_verify`, khớp 1:1 mọi số đếm, số tiền và `pdf_sha256`. Một tiến trình FastAPI cô lập trỏ vào DB phục hồi cho phép khách hàng đăng nhập lại, xem hành trình đã lưu và tải lại Travel Dossier PDF khớp từng byte (`596740fa8ddec5c6...`).

---

## 3. Hành trình Tiến hoá & So sánh Xác thực AI Trực tiếp

| Giai đoạn | Trọng tâm | Trạng thái AI Trực tiếp |
|---|---|---|
| **V1 (Baseline)** | Trải nghiệm biên tập & kho dữ liệu 34 tỉnh / 170 khám phá / 407 thí điểm | Không gọi AI ngoài |
| **V2-01 / V2-01C** | AI Concierge `<dialog>`, SSE streaming, native tool calling | Xác thực Gemini lịch sử riêng của V2-01C |
| **V2-02 / V2-02C** | Personal Journey Workspace, Checkout mô phỏng, Travel Dossier PDF | Xác thực đồng bộ Workspace–Gemini lịch sử riêng của V2-02C |
| **V2-03** | Đăng nhập/Đăng ký tách trang, Local Email Sink, `/account/*` | Fallback cục bộ (`0` chi phí ngoài) |
| **V2-04** | Operations Studio 17 màn hình, 4 vai trò RBAC, Travel Knowledge CMS | Fallback cục bộ (`0` chi phí ngoài) |
| **V2-05** | Nghiệm thu tích hợp, watermark đa tiến trình, tối ưu bộ đệm | Giữ nguyên `ADORA_GEMINI_ENABLED=false` (chờ cấp phép tích hợp cuối) |
| **V2-05C (Nghiệm thu sống)** | Xác thực Gemini trực tiếp sau hợp nhất, sửa CLS, RBAC ghi, cache guard, phục hồi DB có dữ liệu | **ĐÃ XÁC THỰC TRỰC TIẾP** trên **`gemini-3.5-flash-lite`** (`13/24` lượt, sổ cái ngoài Git ghi nhận `40,188` in / `2,811` out+thinking tokens, `\$0.0191`; các bản ghi `turn` hoàn tất trong DB V2-05C ghi `34,243` in / `2,397` out — độ lệch đúng `5,945` in / `414` out khớp chính xác Lượt #1 `2,884/272` + Lượt #2 `3,061/142` của phiên streaming bị khách hàng ngắt giữa chừng; kill-switch chặn `0` lượt gọi khi bật). Giấy phép hết hạn `2026-12-02 13:24:29 +07:00`. |
| **V2 Release (`v2.0.0-internal.1`)** | Cứng hoá 4 Cổng Kỹ thuật (ước lượng token bảo thủ, tách phạm vi telemetry, truy vết phiên bản CMS, RBAC Customer Support & đồng thời PostgreSQL thực tế) | **KHÔNG GỌI AI NGOÀI (`0` lượt)**; tắt mặc định (`ADORA_GEMINI_ENABLED=false`). Bộ ước lượng bảo thủ mới (`3.7 B/tok + framing + tool/continuation`) bao phủ `13/13` lượt V2-05C (+12,08% đến +22,64%, fail-closed khi vượt trần); `AdminAiTelemetry` tách riêng `provider_invocation:*` (ghi cả huỷ/lỗi trong `finally:`) với `turn:*` (không đếm trùng, giữ nguyên dữ liệu lịch sử). |

---

## 4. Ranh giới Trung thực & Bước tiếp theo cho Môi trường Bên ngoài

- **Thanh toán (`isolated-demo-payment-v1` · `100.000 VND`), email (`local_sink`), phương tiện mô phỏng và lưu trú tham chiếu** là ranh giới được thiết kế có chủ đích cho sản phẩm nội bộ V2; không đại diện cho đặt chỗ thật, hóa đơn thuế hay thanh toán thật.
- Để chuyển từ **Tier 1 (Internal Local Product — ĐÃ SẴN SÀNG · `v2.0.0-internal.1`)** sang **Tier 2 (Controlled Closed Pilot)** và **Tier 3 (Public Commercial Production)**, xem chi tiết từng điều kiện tiên quyết trong [ADORA_V2_DEPLOYMENT_PREREQUISITES.md](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/docs/releases/ADORA_V2_DEPLOYMENT_PREREQUISITES.md) và [ADORA_V2_FINAL_RELEASE_REPOSITORY_CLOSURE_REPORT.md](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/docs/reports/ADORA_V2_FINAL_RELEASE_REPOSITORY_CLOSURE_REPORT.md).
