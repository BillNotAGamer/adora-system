import type { Metadata } from "next";
import Link from "next/link";

import { FactList, PolicyPage, PolicySection } from "@/components/layout/policy-page";

export const metadata: Metadata = {
  alternates: { canonical: "/refund-policy" },
  title: "Chính sách hoàn tiền",
  description: "Cách ADORA xử lý khoản chuyển sai, trễ hoặc trùng và cách ghi nhận hoàn tiền.",
};

export default function RefundPolicyPage() {
  return (
    <PolicyPage
      path="/refund-policy"
      title="Chính sách hoàn tiền"
      intro="Trang này nói rõ điều ADORA đang làm với khoản tiền bạn đã chuyển, và điều chưa được quyết định."
    >
      <PolicySection title="Điều kiện và thời hạn">
        <FactList facts={[
          ["Trường hợp được hoàn phí", "refundConditions"],
          ["Thời gian hoàn tiền", "refundTimeframe"],
        ]} />
        <p>Khi các mục này chưa được công bố, ADORA không đưa ra cam kết hoàn phí nào. Hãy cân nhắc điều đó trước khi chuyển khoản.</p>
      </PolicySection>
      <PolicySection title="Khi khoản chuyển chưa khớp">
        <ul>
          <li>Chuyển thiếu, chuyển thừa, chuyển sau hạn hoặc chuyển hai lần đều không được tự động ghi là đã thanh toán.</li>
          <li>Nhân viên ADORA kiểm tra từng khoản với chứng từ ngân hàng. Trang đơn hàng cho bạn biết số tiền ngân hàng đã báo.</li>
          <li>Hãy giữ biên lai và mã đơn, và đừng chuyển thêm trong lúc chờ.</li>
        </ul>
      </PolicySection>
      <PolicySection title="Khi ADORA hoàn tiền">
        <p>Đơn chỉ hiện “Đã hoàn tiền” sau khi có chứng từ ngân hàng của lần chuyển trả. Biên nhận cũ vẫn được giữ để tra cứu.</p>
      </PolicySection>
      <PolicySection title="Chi phí chuyến đi">
        <p>Vé, phòng và dịch vụ bạn mua từ nơi khác theo chính sách hoàn tiền của nơi đó. ADORA không giữ các khoản này.</p>
        <p>Cần hỗ trợ về một khoản chuyển? Xem trang <Link href="/support">Hỗ trợ</Link>.</p>
      </PolicySection>
    </PolicyPage>
  );
}
