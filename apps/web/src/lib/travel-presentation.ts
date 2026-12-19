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
// Transport legs arrive as VN timestamps (smart planning) or clock labels (published CMS options).
export function travelLegTime(value: string): string {
  if (/^\d{4}-\d{2}-\d{2}T/.test(value)) return travelTimestamp(value);
  if (/^\d{2}:\d{2}\b/.test(value)) return value;
  return travelDate(value);
}
export const CLUSTER_STORIES: Record<string, { name: string; line: string }> = {
  hanoi: { name: "Hà Nội", line: "Phố cổ, kiến trúc và bảo tàng, theo nhịp đi của bạn." },
  dalat: { name: "Đà Lạt", line: "Rừng thông, hồ nước và vườn cây cho những ngày thong thả." },
  "danang-hoian": { name: "Đà Nẵng – Hội An", line: "Biển và phố cổ, mỗi nơi có ngày riêng." },
};

const NOTICES: [string, string][] = [
  ["Provisional time fit", "Khung giờ chỉ là dự kiến. Chưa xác minh giờ mở cửa, lối vào, giao thông, phòng và ghế trống."],
  ["All travel durations", "Thời gian và giá di chuyển là ước tính. Đường chim bay không phải đường bộ."],
  ["Internal reference research", "Thông tin địa điểm chỉ để tham khảo. Lịch trình này được xếp theo quy tắc."],
  ["Flight/coach cards", "Chuyến bay và xe khách đều là mô phỏng, không dùng để đi thật."],
  ["No modeled direct", "Chưa có tuyến khứ hồi trực tiếp cho lựa chọn này."],
  ["Return arrives", "Chặng về đến sau ngày cuối. Hãy chọn cách đi nhanh hơn hoặc kéo dài chuyến đi."],
  ["Requested activity", "Chưa đủ điểm hoặc khung giờ như bạn chọn, nên lịch có khoảng trống."],
  ["Reference-only deterministic", "Lịch trình xếp theo quy tắc. Chưa xác minh giờ mở cửa, lối vào, chỗ trống hay tính khả thi; chưa có chi phí hoạt động."],
  ["Visit durations", "Thời gian tham quan là ước tính. Khoảng cách địa lý không phải thời gian đi đường."],
  ["Accessibility, activity", "Chưa xác minh hỗ trợ vận động, cường độ hoạt động và sức chứa nhóm."],
  ["Free-text notes", "Ghi chú được giữ lại nhưng chưa dùng để xếp lịch."],
  ["Verified access", "Chưa thể bảo đảm lối vào hoặc ngân sách như bạn yêu cầu."],
  ["Insufficient matching", "Chưa đủ địa điểm hợp sở thích hoặc vị trí, nên lịch có khoảng trống."],
  ["One day cannot", "Một ngày chưa đủ để đi cả hai khu vực."],
  ["Da Nang and Hoi An", "Đà Nẵng và Hội An được xếp vào ngày riêng; chưa xác minh đường đi giữa hai nơi."],
];
export function planningNotice(value: string): string {
  return NOTICES.find(([prefix]) => value.startsWith(prefix))?.[1] ?? value;
}
