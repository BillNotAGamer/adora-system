import type { Metadata } from "next";
import Link from "next/link";

import { FactList, PolicyPage, PolicySection } from "@/components/layout/policy-page";

export const metadata: Metadata = {
  alternates: { canonical: "/terms" },
  title: "Điều khoản dịch vụ",
  description: "Dịch vụ lập kế hoạch hành trình của ADORA gồm gì, không gồm gì và cách thanh toán.",
};

export default function TermsPage() {
  return (
    <PolicyPage
      path="/terms"
      title="Điều khoản dịch vụ"
      intro="Trang này mô tả cách ADORA hoạt động hiện nay, để bạn biết mình nhận được gì trước khi tạo tài khoản hoặc thanh toán."
    >
      <PolicySection title="Bên cung cấp dịch vụ">
        <FactList facts={[
          ["Đơn vị vận hành", "operatorName"],
          ["Mã số đăng ký", "registrationNumber"],
          ["Địa chỉ", "address"],
        ]} />
      </PolicySection>
      <PolicySection title="ADORA làm gì">
        <p>ADORA giúp bạn chọn điểm đến và sắp xếp các điểm tham quan thành lịch từng ngày. Khi bạn mua dịch vụ, bạn nhận hồ sơ hành trình dạng PDF và biên nhận số tiền đã chuyển.</p>
      </PolicySection>
      <PolicySection title="ADORA không làm gì">
        <ul>
          <li>ADORA không bán và không giữ chỗ cho vé, phòng, bảo hiểm hay dịch vụ của bên khác.</li>
          <li>Giờ chạy, thời lượng và chi phí di chuyển trong lịch là ước tính, không phải một chuyến cụ thể.</li>
          <li>Giờ mở cửa và giá vé tham quan có thể thay đổi. Hãy hỏi lại nơi cung cấp trước khi đi.</li>
          <li>Biên nhận xác nhận số tiền ADORA đã nhận. Đó không phải hóa đơn thuế.</li>
        </ul>
      </PolicySection>
      <PolicySection title="Phí dịch vụ và thanh toán">
        <ul>
          <li>Phí dịch vụ ADORA tách riêng với chi phí chuyến đi. Bạn tự trả chi phí chuyến đi cho nơi cung cấp.</li>
          <li>ADORA tính lại báo giá khi bạn tạo đơn. Nếu phí đã đổi, bạn cần xem và đồng ý lại. Sau khi tạo đơn, phí được giữ nguyên.</li>
          <li>ADORA đang trong giai đoạn trình diễn nên chỉ nhận thanh toán từ tài khoản được chỉ định. Các tài khoản khác xem được báo giá và bản xem trước mã VietQR không thanh toán được.</li>
          <li>Mỗi mã VietQR dùng cho một đơn trong 15 phút, và cần đúng số tiền, đúng nội dung. Khoản chuyển sai hoặc trễ sẽ được kiểm tra thủ công.</li>
        </ul>
        <p>Xem thêm <Link href="/refund-policy">chính sách hoàn tiền</Link>.</p>
      </PolicySection>
      <PolicySection title="Tài khoản của bạn">
        <p>Bạn cần một email thật để xác minh tài khoản. Hãy giữ kín mật khẩu. Bạn xem được các thiết bị đang đăng nhập và đăng xuất chúng trong mục tài khoản.</p>
      </PolicySection>
      <PolicySection title="Trợ lý ADORA">
        <p>Trợ lý có thể dùng AI và có thể trả lời sai. Hãy kiểm tra thông tin quan trọng trước khi đặt vé hay chi tiền.</p>
      </PolicySection>
    </PolicyPage>
  );
}
