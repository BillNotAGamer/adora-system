import type { Metadata } from "next";
import Link from "next/link";

import { FactList, PolicyPage, PolicySection } from "@/components/layout/policy-page";

export const metadata: Metadata = {
  alternates: { canonical: "/privacy" },
  title: "Quyền riêng tư",
  description: "ADORA lưu thông tin gì, dùng để làm gì và gửi cho dịch vụ nào.",
};

export default function PrivacyPage() {
  return (
    <PolicyPage
      path="/privacy"
      title="Quyền riêng tư"
      intro="ADORA chỉ cần một ít thông tin để giữ tài khoản và hành trình của bạn. Trang này nói rõ đó là những gì và đi đến đâu."
    >
      <PolicySection title="ADORA lưu gì">
        <ul>
          <li>Tên hiển thị và email. Mật khẩu chỉ được lưu dưới dạng mã băm, ADORA không đọc được.</li>
          <li>Sở thích du lịch, câu trả lời khảo sát, cuộc trò chuyện và các hành trình bạn lưu.</li>
          <li>Đơn hàng, biên nhận và hồ sơ hành trình.</li>
          <li>Khi bạn chuyển khoản: số tiền, thời điểm, nội dung đối chiếu và mã giao dịch ngân hàng. ADORA không nhận mật khẩu hay mã OTP ngân hàng.</li>
          <li>Phiên đăng nhập, để bạn xem và đăng xuất từng thiết bị.</li>
        </ul>
      </PolicySection>
      <PolicySection title="Dịch vụ ADORA dùng">
        <ul>
          <li>Google Gemini, khi bạn đồng ý dùng AI trong Trợ lý ADORA. Nội dung được lược bỏ thông tin liên hệ dễ nhận biết trước khi gửi. Đừng nhập thông tin nhạy cảm vào cuộc trò chuyện.</li>
          <li>Brevo, để gửi mã xác minh và email về đơn hàng.</li>
          <li>SePay, để báo cho ADORA khi có tiền vào tài khoản ngân hàng nhận phí.</li>
          <li>VietQR, để vẽ mã của đơn thanh toán thật. Bản xem trước mã do ADORA tự vẽ.</li>
          <li>Các nhà cung cấp hạ tầng, để chạy trang web, lưu cơ sở dữ liệu và tệp PDF.</li>
        </ul>
      </PolicySection>
      <PolicySection title="Cookie">
        <p>ADORA dùng cookie để giữ bạn đăng nhập và nối bước xác minh email. Mã JavaScript trên trang không đọc được các cookie này.</p>
      </PolicySection>
      <PolicySection title="Quyền của bạn">
        <p>Bạn sửa được hồ sơ và xóa được hành trình đã lưu trong mục <Link href="/account">tài khoản</Link>. Hiện chưa có nút tự xóa tài khoản. Đơn hàng và chứng từ thanh toán được giữ nguyên để đối soát.</p>
        <FactList facts={[
          ["Liên hệ về dữ liệu cá nhân", "privacyContact"],
          ["Thời gian lưu dữ liệu", "dataRetention"],
          ["Đơn vị vận hành", "operatorName"],
        ]} />
      </PolicySection>
    </PolicyPage>
  );
}
