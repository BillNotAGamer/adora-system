import type { Metadata } from "next";
import Link from "next/link";

import { FactList, PolicyPage, PolicySection } from "@/components/layout/policy-page";

export const metadata: Metadata = {
  alternates: { canonical: "/support" },
  title: "Hỗ trợ",
  description: "Cách tự kiểm tra đơn hàng, khoản chuyển và tài khoản ADORA, cùng thông tin liên hệ.",
};

export default function SupportPage() {
  return (
    <PolicyPage
      path="/support"
      title="Hỗ trợ"
      intro="Phần lớn câu hỏi về đơn hàng có câu trả lời ngay trong tài khoản của bạn."
    >
      <PolicySection title="Liên hệ">
        <FactList facts={[
          ["Email", "supportEmail"],
          ["Điện thoại", "supportPhone"],
          ["Giờ hỗ trợ", "supportHours"],
        ]} />
      </PolicySection>
      <PolicySection title="Đã chuyển tiền nhưng đơn chưa cập nhật">
        <ul>
          <li>Mở đơn trong mục <Link href="/account/orders">Đơn hàng</Link> và chờ vài phút. Trang tự kiểm tra lại.</li>
          <li>Đừng chuyển thêm lần nữa và đừng tạo đơn mới cho cùng khoản tiền.</li>
          <li>Giữ biên lai ngân hàng, mã đơn và mã đối chiếu. ADORA cần các mã này để tìm giao dịch.</li>
        </ul>
      </PolicySection>
      <PolicySection title="Mã VietQR đã hết hạn">
        <p>Nếu bạn chưa chuyển tiền, hãy mở đơn và bấm “Lấy báo giá mới”. Nếu đã chuyển, hãy chờ kết quả đối soát trên trang đơn.</p>
      </PolicySection>
      <PolicySection title="Tải lại biên nhận hoặc hồ sơ">
        <p>Các tệp PDF nằm trong mục <Link href="/account/documents">Tài liệu & biên nhận</Link>. Chỉ tài khoản đã mua mới tải được.</p>
      </PolicySection>
      <PolicySection title="An toàn">
        <p>ADORA không hỏi mật khẩu, mã OTP ngân hàng hay số thẻ của bạn qua email hoặc tin nhắn.</p>
      </PolicySection>
    </PolicyPage>
  );
}
