// Display only: ISO storage and API values remain unchanged.
export function travelDate(value: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  return match ? `${match[3]}/${match[2]}/${match[1]}` : "Ngày chưa xác định";
}
export function travelTimestamp(value: string | number): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Thời điểm chưa xác định";
  return new Intl.DateTimeFormat("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(date) + " (UTC+7)";
}
export const CLUSTER_STORIES: Record<string, { name: string; line: string }> = {
  hanoi: { name: "Hà Nội", line: "Phố, kiến trúc và những lớp ký ức. Một góc nhìn văn hoá đa dạng, theo nhịp riêng." },
  dalat: { name: "Đà Lạt", line: "Khoảng thở bên cảnh quan và vườn cây. Dành thời gian cho những ngày thong thả." },
  "danang-hoian": { name: "Đà Nẵng – Hội An", line: "Hai vùng khám phá, những ngày riêng biệt. Để văn hoá và cảnh quan có đủ khoảng cách." },
};

const NOTICES: [string, string][] = [
  ["Provisional time fit", "Khung giờ chỉ là bản phác thảo. Giờ mở cửa, quyền tiếp cận, giao thông, phòng và ghế trống chưa xác minh."],
  ["All travel durations", "Thời lượng và giá di chuyển là giả định biên tập. Khoảng cách đường thẳng không phải tuyến đường bộ."],
  ["Internal reference research", "Chỉ tham chiếu nội bộ; không nâng hạng R3 hay cấp quyền xuất bản. AI trực tiếp không tham gia ghép lịch trình này."],
  ["Flight/coach cards", "Lựa chọn bay/xe khách chỉ là mô phỏng. DEMO — NOT VALID FOR TRAVEL."],
  ["No modeled direct", "Chưa có kết nối khứ hồi trực tiếp trong mô hình. Không thêm chuyến hoặc dịch vụ nối tiếp giả định."],
  ["Return arrives", "Chặng về đến sau ngày cuối yêu cầu. Cần chọn phương án nhanh hơn hoặc kéo dài chuyến đi; không giấu thời gian này trong lịch trình."],
  ["Requested activity", "Chưa đáp ứng đủ số điểm hoặc khung giờ yêu cầu. Khoảng trống được giữ lại, không thêm địa điểm giả."],
  ["Reference-only deterministic", "Bản tham chiếu theo quy tắc, không phải AI trực tiếp. Danh tính và toạ độ không bảo đảm giờ mở cửa, tiếp cận, chỗ trống hay tính khả thi. Chi phí hoạt động chưa biết."],
  ["Visit durations", "Thời lượng thăm là ước tính lập kế hoạch, không phải lịch của đơn vị vận hành. Khoảng cách địa lý không phải thời gian đường bộ."],
  ["Accessibility, activity", "Khả năng tiếp cận, cường độ hoạt động và sức chứa nhóm chưa được xác minh."],
  ["Free-text notes", "Ghi chú được giữ lại nhưng không được diễn giải trong bản xem trước theo quy tắc."],
  ["Verified access", "Nguồn hiện có không đáp ứng yêu cầu bảo đảm quyền tiếp cận hoặc ngân sách."],
  ["Insufficient matching", "Chưa đủ tham chiếu phù hợp về sở thích hoặc địa lý. Các khoảng trống được giữ lại."],
  ["One day cannot", "Một ngày chưa đủ để khám phá hai khu vực theo chính sách tách ngày."],
  ["Da Nang and Hoi An", "Đà Nẵng và Hội An được xếp vào ngày riêng; di chuyển giữa hai vùng chưa được xác minh."],
];
export function planningNotice(value: string): string {
  return NOTICES.find(([prefix]) => value.startsWith(prefix))?.[1] ?? value;
}
