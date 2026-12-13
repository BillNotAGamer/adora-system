# ADORA V2.1-06 — Báo giá động và thanh toán VietQR

Ngày 13/12/2026, giờ Việt Nam. Nhánh `feature/adora-v2.1-commercial-integrations`.

## Bàn giao chủ hệ thống

**Webhook** — `https://adora-api-3baf.onrender.com/api/v1/service-commerce/webhooks/sepay`

**Migration** — `0012_sepay_demo`, kế tiếp `0011_survey_discovery_ai`.

Mã nguồn hỗ trợ trình diễn chuyển khoản thật đúng **2.000 ₫** theo danh sách UUID khách hàng. Cả hai công tắc SePay mặc định tắt. Trước khi chạy thử thật, chủ hệ thống cần xác minh và sửa `SEPAY_BANK_CODE` trong `sepay.env`. Giá trị hiện tại chưa khớp danh mục VietQR dành cho các ngân hàng hỗ trợ webhook SePay. Đã xác thực cú pháp khóa webhook và tạo khóa ký báo giá độc lập 32 byte trong tệp ngoài Git. Dashboard SePay là nơi xác nhận khóa thuộc webhook và tài khoản đã liên kết, đang hoạt động, nhận được chuyển khoản vào tài khoản chính. [Danh mục VietQR](https://vietqr.app/banks.json), [Tài khoản hỗ trợ webhook](https://developer.sepay.vn/vi/sepay-webhooks/tai-khoan-ngan-hang)

### Cấu hình Render

| Biến | Giá trị cần đặt khi chủ hệ thống cho phép |
| --- | --- |
| `ADORA_SEPAY_DEMO_ENABLED` | `false` khi triển khai ban đầu. Dùng `true` trong đợt trình diễn được duyệt. |
| `ADORA_SEPAY_WEBHOOK_ENABLED` | `false` khi triển khai ban đầu. Dùng `true` khi đã cấu hình và kiểm tra tài khoản nhận. |
| `ADORA_SEPAY_DEMO_CUSTOMER_IDS` | Mảng JSON chứa UUID tài khoản thử được chỉ định. |
| `SEPAY_BANK_CODE` | Mã hoặc BIN VietQR của ngân hàng liên kết SePay. |
| `SEPAY_GATEWAY` | Tùy chọn. Tên ngân hàng trong payload SePay, phải khớp ngân hàng từ mã VietQR. |
| `SEPAY_ACCOUNT_NUMBER`, `SEPAY_ACCOUNT_NAME` | Tài khoản nhận chính và tên chủ tài khoản trên chứng từ ngân hàng. |
| `SEPAY_WEBHOOK_API_KEY` | Khóa API Key dành riêng cho webhook SePay. |
| `QUOTE_SIGNING_SECRET` | Khóa HMAC riêng được tạo bằng bộ sinh ngẫu nhiên mật mã. |
| `SEPAY_PAYMENT_PREFIX`, `QUOTE_TTL_MINUTES`, `PAYMENT_DEMO_FIXED_AMOUNT` | `ADORA`, `15`, `2000`. |
| `ADORA_CLOUD_CATALOG_PROFILE` | `public_unrestricted`. |

Giữ khóa Origin Auth, cấu hình Redis, cookie bảo mật và các khóa outbox hiện hành. Các biến SePay nằm tại Render. Vercel sử dụng kết nối backend sẵn có qua `ADORA_BACKEND_BASE_URL` và `ADORA_ORIGIN_AUTH_SECRET`. Khóa này phải khớp với Render sau khi xoay vòng.

### Sao lưu, phát hành và khôi phục

1. Sau khi có phê duyệt phát hành, tạo bản sao lưu PostgreSQL dạng custom với `pg_dump --format=custom --file=<archive>` bằng kết nối quản trị được cấp quyền. Lưu bản sao và báo cáo phục hồi ở thư mục bảo mật ngoài Git. Khôi phục bằng `pg_restore --exit-on-error --dbname=<isolated-database> <archive>` vào PostgreSQL/PostGIS biệt lập. Kiểm tra revision, số bản ghi đơn hàng, chứng từ và quyền truy cập. Tính SHA-256 cho bản sao và báo cáo, ghi thời điểm phục hồi vào manifest theo `UpgradeBackupEvidence`. Manifest phải dưới 24 giờ.
2. Từ `services/api`, cấu hình `SUPABASE_MIGRATION_DATABASE_URL` bằng kết nối TLS direct hoặc Session Pooler cổng 5432. Chạy chế độ `plan` của CLI để xác nhận revision hiện hành. Sau khi chủ hệ thống duyệt, chạy lệnh dưới đây bằng Python trong `.venv`.

   ```text
   python scripts/supabase_upgrade.py --mode apply --from-revision 0011_survey_discovery_ai --to-revision 0012_sepay_demo --backup-manifest <manifest> --i-confirm-owner-approval
   ```

3. Trên Render, triển khai thủ công commit đã qua CI. Giữ hai công tắc ở `false` trong lần khởi động đầu. Kiểm tra liveness và readiness qua đường gọi có Origin Auth. Trên Vercel, triển khai cùng commit, kiểm tra phiên khách hàng và quản trị, cùng danh mục công khai `public_unrestricted`.
4. Nếu cần dừng cấp QR, đặt `ADORA_SEPAY_DEMO_ENABLED=false`. Có thể giữ webhook bật với khóa đã xác minh để thu nhận giao dịch đã chuyển trước đó. Bảo toàn sổ giao dịch và chứng từ. Migration từ chối downgrade khi đã có đơn VietQR hoặc bản ghi chuyển khoản. Khi có dữ liệu tài chính, phục hồi bản sao vào DB biệt lập trước, đối chiếu mọi chuyển khoản sau thời điểm backup từ SePay và sao kê, rồi trình chủ hệ thống duyệt phương án khôi phục.

### Dashboard SePay

1. Liên kết đúng tài khoản nhận. Chọn **Có tiền vào**, **Tài khoản chính**, **Không nhận VA**. Kiểm tra SePay đang hỗ trợ webhook cho phương thức liên kết đang dùng. Chọn đúng tài khoản thay vì toàn bộ tài khoản công ty.
2. Trong **Cấu hình Công ty → Cấu hình chung → Cấu trúc mã thanh toán**, bật nhận diện và thêm mẫu `ADORA`. Hậu tố tối thiểu và tối đa đều **16**, loại **Số và chữ**, trạng thái **Đang hoạt động**. Webhook nhận cả giao dịch thiếu mã để đưa vào đối soát. Tắt hai bộ lọc chỉ gửi khi có mã và lọc theo tiền tố.
3. Chọn **POST JSON** tới URL ở trên. Dùng xác thực **API Key**, đặt khóa tương ứng với `SEPAY_WEBHOOK_API_KEY`. Bật **Tự động gửi lại khi server trả lỗi** và cảnh báo lỗi gửi tới kênh vận hành. Không dùng **Gửi thử** với webhook production.
4. SePay gửi `Authorization: Apikey …` và JSON gồm ID giao dịch, ngày giờ ngân hàng, tài khoản, chiều chuyển, số tiền, nội dung, mã thanh toán và tham chiếu ngân hàng. API trả HTTP 200 với `{"success":true}` sau commit. SePay chờ tối đa 30 giây và retry tối đa 7 lần trong khoảng 33 phút cho lỗi kết nối, timeout hoặc HTTP ngoài 2xx khi bật tùy chọn. Render Free có thể khởi động khoảng một phút. Nếu nhật ký còn lần lỗi hoặc trả 2xx thiếu nội dung xác nhận, chủ tài khoản có quyền SePay gửi lại giao dịch thật từ nhật ký sau khi backend sẵn sàng. Có thể tra giao dịch trong SePay hoặc ngân hàng để đối chiếu, rồi xử lý giao dịch đã nhập sổ bằng quyền `payments.reconcile` trong Operations Studio. [Tạo webhook](https://developer.sepay.vn/vi/sepay-webhooks/tao-webhook), [Xác thực và retry](https://docs.sepay.vn/tich-hop-webhooks.html), [Cấu trúc mã](https://developer.sepay.vn/vi/sepay-webhooks/cau-hinh-ma-thanh-toan), [Render Free](https://render.com/docs/free)

### Trình diễn 2.000 ₫ có kiểm soát

Sau khi hoàn tất các cổng phát hành, xác minh tài khoản nhận thật, đặt allowlist một UUID và bật webhook rồi bật cấp QR. Đăng nhập bằng tài khoản thử và mở `/checkout` trên `https://adora-system-five.vercel.app`. Kiểm tra đơn có tổng phí dịch vụ, khoản trình diễn **2.000 ₫** và checkbox đồng ý thu tiền thật. Tạo đơn và đối chiếu chủ tài khoản, số tiền, mã duy nhất `ADORA` và thời hạn. **Chỉ chủ hệ thống thực hiện một lần chuyển khoản.**

Quan sát trạng thái đơn, dòng giao dịch trong SePay và Operations Studio, rồi tải biên nhận **2.000 ₫**. Đối chiếu giờ ngân hàng và chứng từ, xác nhận một công việc fulfillment theo đơn. Nếu quá hạn hoặc số tiền lệch, kiểm tra sổ và sao kê trước khi thao tác quản trị. Sau nghiệm thu, tắt cấp QR và xử lý nốt giao dịch liên quan.

Các cổng phát hành chủ hệ thống còn quản lý gồm xoay vòng thông tin xác thực đang chờ, xác minh ngân hàng và khóa webhook, sao lưu có chứng cứ khôi phục, migration và deploy đã duyệt, xác minh danh mục công khai, kích hoạt Brevo và lưu trữ R2 riêng tư trên môi trường hosted. Việc triển khai lần này sử dụng môi trường cục bộ và GitHub CI. Supabase live, dashboard thanh toán và ngân hàng thuộc đợt phát hành do chủ hệ thống thực hiện.

## Hành vi và quyết định triển khai

- Báo giá VietQR được tính từ hành trình đã lưu. Chính sách trình diễn chọn phí cơ sở theo catalog ADORA, 12.500 ₫ cho mỗi khách bổ sung, 3.500 ₫ cho công việc chuẩn bị mỗi điểm tham quan và ưu đãi nhóm 7,5% từ 5 khách. Làm tròn ưu đãi đến đồng gần nhất, nửa đồng làm tròn lên. Các dòng giá có nguồn và phiên bản. Chi phí di chuyển là ước tính tách riêng. Vé, lưu trú và ăn uống chưa có giá xác minh.
- HMAC-SHA256 với khóa riêng ràng buộc khách hàng, phiên bản hành trình, thời hạn 15 phút, các dòng giá và khoản thực trả. Checkout chỉ tiêu thụ báo giá một lần. Khóa idempotency và dấu vân tay yêu cầu cho phép thử lại cùng một lần xác nhận. Luồng mô phỏng dùng hợp đồng cũ để đọc lại đơn và biên nhận lịch sử.
- `grand_total` ghi phí ADORA theo báo giá, `charge_amount` ghi khoản chuyển trình diễn cố định, `received_amount` ghi khoản đã phân bổ và xác nhận cho đơn. Các khoản lệch, sau hạn, chưa ghép, hoặc chuyển thêm vẫn có số tiền thực tế trong sổ ngân hàng. QR dùng `https://vietqr.app/img` và tham chiếu nguyên vẹn. [QR VietQR động](https://docs.sepay.vn/tao-qr-code-vietqr-dong.html)
- PostgreSQL xử lý giao dịch theo ID SePay, tài khoản, tham chiếu và thời điểm ngân hàng tại UTC+7 với độ chính xác một giây. Bản sao có dữ liệu xung đột được đánh dấu và kiểm toán. Một đơn đã thanh toán giữ nguyên số tiền xác nhận khi có khoản chuyển thêm. Nhân viên được quyền chỉ có thể xác nhận bằng chuyển khoản đã ghi sổ đúng 2.000 ₫, khi đối chiếu chứng từ và ghi lý do.
- Xác nhận thanh toán và ghi outbox cùng một transaction. Gửi email, dựng PDF và lưu bản sao R2 diễn ra sau xác nhận. Các PDF mới hỗ trợ Unicode, trích xuất chữ và phân trang. PDF lịch sử đã phát hành giữ nguyên byte. Biên nhận VietQR ghi số tiền thực nhận. Hồ sơ hành trình tiếp tục là tài liệu tham khảo.
- Trạng thái được đọc từ PostgreSQL qua SSE theo quyền sở hữu, với polling dự phòng. Tắt Redis sau khi ghi giao dịch vẫn đọc được trạng thái và tải biên nhận. Luồng xác thực và tạo đơn vẫn dùng rate limiting hiện hữu.

## Bằng chứng kiểm thử

- PostgreSQL 18 và PostGIS 3.6.4 riêng, Redis riêng trên loopback. Alembic nâng cấp, hạ cấp khi sổ trống, nâng cấp lại, kiểm tra drift và chạy thử CLI thuần loopback từ `0011` lên `0012`. Audit thấy 56 bảng, 685 cột. DB smoke đạt. Bản sao cục bộ khôi phục sang database riêng giữ cùng revision và số bản ghi đơn VietQR, chuyển khoản, PDF biên nhận.
- Hồi quy API dùng kho dữ liệu ngoài Git và DB cục bộ riêng. **617 ca đạt, 0 bỏ qua**, gồm 99 ca mà CI checkpoint không chạy do thiếu dữ liệu ngoài Git hoặc đích bootstrap biệt lập. Nhóm tài chính có 9 ca. Ruff, mypy, JS lint, typecheck và 101 test web đều đạt. Build Next.js/Expo và Docker production đạt, container chạy với UID 10001 và dựng được PDF.
- Chrome chạy qua Next.js production build và FastAPI trên loopback. Đã kiểm tra màn hình desktop/mobile, đồng ý chuyển tiền, QR, tải lại, SSE, polling dự phòng, biên nhận, hồ sơ, lọc giao dịch và xác nhận có kiểm toán trong Operations Studio.
- Toàn bộ ảnh và PDF mẫu sử dụng tài khoản tổng hợp, QR giả lập đã chặn request ra ngoài, webhook loopback và sổ thử nghiệm. Tệp thu thập nằm trong [thư mục bằng chứng](evidence/V2.1-06-PAYMENT/). CI của nhánh có tại [GitHub Actions](https://github.com/BillNotAGamer/adora-system/actions/workflows/ci.yml?query=branch%3Afeature%2Fadora-v2.1-commercial-integrations).
