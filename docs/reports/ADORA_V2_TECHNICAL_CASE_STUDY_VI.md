# Nghiên Cứu Tình Huống Kỹ Thuật & Kiến Trúc Sản Phẩm ADORA V2 (V1 → V2-05)

**Tài liệu:** Case Study Kiến Trúc Hệ Thống & Sản Phẩm Thương Mại Số ADORA  
**Phiên bản:** Hoàn tất chu kỳ nghiệm thu tích hợp V2-05 (`feature/adora-v2-commercial-product`)  
**Phạm vi trung thực:** Nền tảng du lịch tương tác đầy đủ (Khách hàng + Vận hành/CMS + Hồ sơ Travel Dossier) chạy thực tế trên FastAPI + PostgreSQL/PostGIS + Redis + Next.js 16, giữ ranh giới mô phỏng minh bạch cho thanh toán demo, email cục bộ và phương tiện tham chiếu.

---

## 1. Bối cảnh & Bài toán Sản phẩm

ADORA khởi đầu từ một showcase trải nghiệm điện ảnh (V1) kèm nền tảng dữ liệu địa lý Việt Nam đã đối chiếu (34 tỉnh/đơn vị hành chính, 170 điểm tham chiếu khám phá quốc gia gồm 44 điểm neo đô thị và 126 điểm tham quan, cùng 407 hoạt động đủ điều kiện ghép lịch trình trên 3 cụm thí điểm: Hà Nội `215`, Đà Nẵng – Hội An `138`, Đà Lạt `54`).

Thách thức cốt lõi của lộ trình V2 không phải là "vẽ thêm màn hình" mà là giải quyết **4 bài toán kiến trúc thật** cùng lúc:

1. **Chống ảo giác AI (Anti-Hallucination Grounding):** Làm sao xây dựng trợ lý du lịch hội thoại tự nhiên nhưng tuyệt đối không bịa đặt địa điểm, không bịa lịch trình cho các tỉnh chưa đủ độ phủ, và không truyền dữ liệu ODbL/PII trái phép ra mô hình ngoài?
2. **Đồng bộ hai chiều giữa Hội thoại AI & Không gian Làm việc (Bidirectional Concierge ↔ Workspace):** Khách hàng có thể bắt đầu bằng trò chuyện tự nhiên, sau đó chỉnh sửa trực tiếp nhịp độ, số ngày, phương tiện, thay thế hoặc sắp xếp điểm dừng trong Workspace mà vẫn bảo toàn tính khả thi thời gian và đồng bộ phiên bản (`expected_revision` optimistic locking).
3. **Vận hành Trực tiếp không gián đoạn (Live CMS & Governance):** Biên tập viên và Quản trị viên cần chỉnh sửa nội dung, ảnh bản quyền, mẫu di chuyển, khu vực lưu trú, và nút ngắt khẩn cấp AI ngay trong Operations Studio — có tách biệt tác giả/người duyệt, xuất bản tức thì tới mọi tiến trình khách hàng mà **không làm biến đổi bất kỳ hồ sơ Travel Dossier hay đơn hàng đã chốt nào trong quá khứ**.
4. **An toàn Bảo mật & Tính Tái lập Địa phương (Security & Reproducibility):** Toàn bộ hệ thống phải chạy lại được hoàn toàn độc lập ngoài Git, không rò rỉ bí mật, phân tách chặt JWT/Cookie giữa Khách hàng và Nhân sự quản trị, và vượt qua ma trận kiểm thử RBAC tự động.

---

## 2. Kiến trúc Tổng thể ADORA V2

```mermaid
flowchart LR
  subgraph Client["Tầng Trải Nghiệm (Next.js 16 · 64 Routes)"]
    CUI["Khách hàng: / · /destinations · /journey · /account · /checkout"]
    AUI["Quản trị: /admin/login · /admin/* (Operations Studio)"]
    BFF["Next.js Route Handlers (BFF)\nHttpOnly Cookies · Origin Check · Allowlist"]
  end

  subgraph API["FastAPI Modular Monolith (114 modules)"]
    ID["Identity & Account Lifecycle\nArgon2id · JWT Scope Separation · Local Email Sink"]
    CC["AI Concierge & Journey Workspace\nNative Tools · Fallback Engine · Optimistic Lock"]
    CM["Service Commerce & Travel Pack\nHMAC Quote · Idempotency · Chromium PDF"]
    AD["Admin Operations & Travel Knowledge CMS\nRBAC 4 Roles · Approval Workflow · Audit Log"]
    WM["PostgreSQL Watermark Cache\nCross-Worker Consistency"]
  end

  subgraph Data["Tầng Lưu Trữ & Hạ Tầng"]
    PG[("PostgreSQL 16 + PostGIS\nAlembic 0007 (47 bảng · 505 cột)")]
    RD[("Redis 7\nFail-Closed Rate Limiter")]
    FS["External Workspace & Media Store\n(Ngoài Git · SHA-256 Pinned)"]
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

### Các Quyết định Kiến trúc Then chốt (ADRs thực tế)

1. **Backend-for-Frontend (BFF) Allowlist & Phân tách Phiên (V2-03 & V2-04):**
   - Cookie phiên khách hàng (`adora_access` / `adora_refresh`) và nhân sự quản trị (`adora_admin_access` / `adora_admin_refresh`) hoàn toàn tách biệt về tên cookie, `path` (`/api/admin`), và claim `scope` (`customer` vs `admin`) trong JWT.
   - Ngay cả một tài khoản có vai trò `super_admin` trong cơ sở dữ liệu cũng bị trả về `403 Forbidden` nếu gửi JWT có `scope="customer"` tới `/api/v1/admin/*`.
   - Tuyến tải tài liệu khách hàng (`/api/customer?resource=commerce&action=travel-pack`) yêu cầu thêm header ràng buộc danh tính `X-Adora-Expected-Customer` để triệt tiêu nguy cơ đọc chéo phiên.

2. **Tính Nhất quán Đa Tiến trình bằng PostgreSQL Watermark (V2-05):**
   - Trong kiểm toán V2-05, chúng tôi phát hiện bộ đệm overlay CMS trước đó dùng biến toàn cục theo từng tiến trình (`_CACHE_GENERATION`), dẫn đến nguy cơ tiến trình B phục vụ dữ liệu cũ sau khi tiến trình A xuất bản hoặc rollback.
   - Giải pháp thay thế bằng **một truy vấn watermark duy nhất trên PostgreSQL** (`_WATERMARK_QUERY`) tổng hợp phiên bản xuất bản đang hiệu lực + băm trạng thái media/vận chuyển/lưu trú/cấu hình AI/kill-switch.
   - Kết quả đo thực nghiệm trên **hai tiến trình uvicorn độc lập** (`127.0.0.1:8138` và `127.0.0.1:8139`): tiến trình B phản ánh bản xuất bản v1, v2 và rollback ngay ở **yêu cầu đầu tiên** (`116.38 ms` cho xuất bản, `62.10 ms` cho rollback), không có cửa sổ đọc trộn phiên bản và không tạo điểm lỗi đơn trên Redis.

3. **Tối ưu Hiệu năng Dựa trên Đo đạc (V2-05 Workstream E):**
   - Benchmark ban đầu cho thấy `GET /api/v1/concierge/destinations` đạt p95 `289.46 ms` và tải đồng thời 10 luồng chỉ đạt `4.54 req/s` do mỗi request đều đọc và băm lại toàn bộ tập dữ liệu tham chiếu từ đĩa qua `demo_planning.knowledge.load()`.
   - Mà không sửa bất kỳ file nào trong mô-đun cố định `demo_planning/*.py`, chúng tôi bổ sung tầng đệm `get_cached_knowledge()` khóa theo `(workspace_path, manifest_mtime_ns)` và đệm kết quả `build_editorial_catalog()` khóa theo `(manifest_sha256, overlay.watermark)`.
   - Kết quả đo lại thực tế:
     - `GET /api/v1/concierge/destinations` p95 giảm từ **`289.46 ms` → `36.31 ms`** (**nhanh hơn 8,0×**).
     - `GET /api/v1/concierge/destinations/da-lat` p95 giảm từ **`291.05 ms` → `33.95 ms`** (**nhanh hơn 8,6×**).
     - `POST /api/v1/concierge/conversations/{id}/workspace` p95 giảm từ **`305.94 ms` → `68.75 ms`** (**nhanh hơn 4,5×**).
     - Tải đọc đồng thời 50 request / 10 worker tăng từ **`4.54 req/s` → `95.66 req/s`** (**nhanh hơn 21,1×**, tỷ lệ lỗi `0%`).

4. **Bất biến Dữ liệu Thương mại & Tài liệu Travel Dossier:**
   - Báo giá dịch vụ (`ADORA-PLANNING-DEMO`, cố định `100.000 VND`) được ký HMAC phía máy chủ; mọi sửa đổi số tiền hoặc SKU đều bị từ chối (`422`).
   - Khi đơn chuyển sang `paid_demo`, trigger PostgreSQL `adora.guard_order_journey()` khóa ghi một lần (`write-once`) đối với bản chụp hành trình và `pdf_bytes`. Các đợt xuất bản CMS về sau không bao giờ làm thay đổi tài liệu khách đã mua; hàm băm SHA-256 giữa lượt tải của khách hàng và lượt tải có ghi nhật ký kiểm toán của Super Admin khớp từng byte (`f40bf579...`).

5. **Kiểm soát Ảnh Bản quyền & Loại bỏ Lỗi Hiển thị (V2-05):**
   - Mọi ảnh tải lên qua CMS được kiểm tra magic bytes nghiêm ngặt (chỉ chấp nhận `PNG/JPEG/WEBP`, từ chối `SVG/HTML/JS` với `422`), lưu ngoài kho Git, gắn `Cache-Control: no-store` để thu hồi lập tức (`404`) khi chuyển sang `archived`, và gắn `unoptimized` trên `<Image>` của Next.js 16 đối với đường dẫn proxy `/api/*` để loại bỏ hoàn toàn lỗi `400 INVALID_IMAGE_OPTIMIZE_REQUEST`.

---

## 3. Hành trình Tiến hoá Qua 7 Cột mốc

| Giai đoạn | Trọng tâm | Đóng góp kiến trúc cốt lõi |
|---|---|---|
| **V1 (Baseline)** | Trải nghiệm biên tập & dữ liệu nền | Giao diện điện ảnh, PostGIS baseline `0001_adora`, tập dữ liệu 34 tỉnh / 170 khám phá / 407 điểm thí điểm. |
| **V2-01 / V2-01C** | AI Concierge hội thoại sống | Modal `<dialog>` nhập vai, streaming SSE, native tool calling, xác thực Gemini thật (trong ngân sách riêng của V2-01C) và chế độ fallback trung thực. |
| **V2-02 / V2-02C** | Không gian Hành trình & Checkout | Personal Journey Workspace chỉnh sửa trực tiếp hai chiều, bản đồ tọa độ minh bạch, xử lý chuyến về qua đêm, Checkout mô phỏng và Travel Dossier PDF. |
| **V2-03** | Danh tính & Tài khoản Cá nhân | Tách hoàn toàn trang `/login`, `/register`, `/verify-email`, `/forgot-password`, `/reset-password`, Local Email Sink và trung tâm `/account/*`. |
| **V2-04** | Nền tảng Quản trị & Vận hành | Operations Studio 17 màn hình, 4 vai trò RBAC (`super_admin`, `operations_manager`, `content_editor`, `customer_support`), Travel Knowledge CMS duyệt 2 bước, kiểm toán bất biến. |
| **V2-05** | Nghiệm thu Tích hợp & Cứng hoá | Watermark đa tiến trình, phủ đầy đủ 170 + 407 thực thể CMS, tối ưu tốc độ `8×–21×`, kiểm chứng `196/196` RBAC, `pg_dump/pg_restore`, `538` test backend, `82` test web, 10 video thực tế. |

---

## 4. Bài học Kỹ thuật & Giới hạn Trung thực Còn lại

1. **Giới hạn Xác thực Gemini Trực tiếp ở V2-05:** Vì prompt V2-05 không cấp thêm ngân sách gọi Gemini ngoài, toàn bộ V2-05 giữ `ADORA_GEMINI_ENABLED=false` (`0` lượt gọi ngoài). Để đóng trọn vẹn cổng nghiệm thu AI trực tiếp sau hợp nhất V2-04/V2-05, cần một lệnh cấp ngân sách V2-05 riêng biệt từ Product Owner.
2. **CLS trên hai trang nạp dữ liệu phía client:** Trong đo đạc phòng lab, 6/8 tuyến đạt `CLS ≤ 0.0456`, riêng `/destinations/da-lat` (`1.1351`) và `/journey` (`0.8955`) có dịch chuyển bố cục khi thay thế skeleton ngắn bằng nội dung chi tiết. Chuyển truy vấn dữ liệu ban đầu sang Next.js Server Component là bước tối ưu rõ ràng trước khi mở thử nghiệm bên ngoài.
3. **Ranh giới Thương mại & Hạ tầng Production:** Thanh toán (`isolated-demo-payment-v1`), email (`local_sink`), phương tiện và khu vực lưu trú vẫn là mô phỏng có kiểm soát — tuyệt đối không được quảng bá là hệ thống đặt vé/thu tiền thật cho tới khi hoàn thiện các điều kiện trong [release-readiness-matrix.md](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/docs/reports/release-readiness-matrix.md).
