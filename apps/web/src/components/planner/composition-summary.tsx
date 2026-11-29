"use client";

import { travelDate, travelTimestamp, planningNotice } from "@/lib/travel-presentation";
import type { Composition } from "@/lib/smart-travel";
import { clock } from "@/lib/smart-travel";
import { formatDemoVnd } from "@/lib/commerce-contract";

const AREA_LABELS: Record<string, string> = { hanoi: "Hà Nội", dalat: "Đà Lạt", danang: "Đà Nẵng", hoian: "Hội An" };
const LEG_LABELS: Record<string, string> = { "arrival transfer": "Chặng đón về khu lưu trú", "departure transfer": "Chặng ra điểm khởi hành", "inter-area transfer": "Chuyển giữa các khu vực", "accommodation-area to activity": "Từ khu lưu trú đến tham chiếu", "between activity references": "Giữa các tham chiếu hoạt động" };

export function CompositionSummary({ value }: { value: Composition }) {
  const hubLabel = (id: string) => { const hub = value.hubs.find(h => h.id === id); return hub ? `${hub.name} (${hub.code})` : id; };
  return <section className="smart-composition" data-smart-composition aria-label="Hành trình và vận chuyển đã ghép">
    <p className="cxp04-eyebrow">04 · {value.request.days} ngày / {value.request.days - 1} đêm</p>
    <h3>Mỗi ngày, một khoảng thở.</h3><p>{travelDate(value.request.start_date)} · {value.request.travelers} người · ngày giờ Asia/Ho_Chi_Minh (UTC+7)</p>
    {[value.inbound, value.outbound].map((o, i) => o ? <div className="smart-route" key={`${i}-${o.id}`}><strong>{i === 0 ? "Lượt đến" : "Lượt về"} · {o.mode === "flight" ? "Chuyến bay mô phỏng" : o.mode === "coach" ? "Xe khách mô phỏng" : "Di chuyển tại chỗ"} · {o.carrier}</strong><p>{hubLabel(o.origin_hub)} → {hubLabel(o.destination_hub)}</p><p>{travelTimestamp(o.departure)} → {travelTimestamp(o.arrival)}</p><p>{o.estimated_door_to_door_minutes} phút từ cửa đến cửa · {formatDemoVnd(o.illustrative_fare_vnd)} / người · mô phỏng, không thể đặt.</p></div> : null)}
    <p className="reference-warning"><strong>DEMO — NOT VALID FOR TRAVEL</strong><br />Thời gian, phương tiện và giá minh hoạ không phải dịch vụ được xác nhận. Không có PNR, QR hay vé nhà cung cấp.</p>
    <details><summary>Danh tính địa lý sân bay có nguồn</summary><ul>{value.hubs.map(h => <li key={h.id}><a href={h.source_url} target="_blank" rel="noreferrer">{h.name} · {h.code}</a><p>{h.latitude}, {h.longitude} · {h.license} · quan sát {h.observed}. Địa lý có nguồn, không xác nhận vận hành hoặc tuyến bay.</p></li>)}</ul></details>
    <details><summary>Khu vực lưu trú & chặng di chuyển ước tính</summary><p>{value.accommodation.label}</p><p>Giá phòng và tồn phòng: chưa biết. Điểm neo: {value.accommodation.anchor_source_id}</p><ul>{value.local_legs.map((leg, i) => <li key={i}>Ngày {leg.day} · {LEG_LABELS[leg.kind] ?? leg.kind} · {leg.estimated_minutes} phút · {formatDemoVnd(leg.illustrative_cost_vnd)} / nhóm · ước tính, không phải thời gian đường bộ đã đo.</li>)}</ul></details>
    <div className="smart-time-summary">{value.days.map(day => <p key={day.day}>Ngày {day.day} · {travelDate(day.date)} · {AREA_LABELS[day.area] ?? day.area}<br />Khung tham chiếu {clock(day.free_from_minute)}–{clock(day.free_until_minute)}, dự trù nghỉ {day.rest_minutes} phút · {day.visits.length} điểm phù hợp.</p>)}</div>
    <p><strong>{formatDemoVnd(value.estimated_transport_subtotal_vnd)}</strong> · tổng vận chuyển mô phỏng cho nhóm, không phải tổng ngân sách chuyến đi.</p><p>Phòng ở, ăn uống, vé tham quan: chưa biết. Không cộng chi phí mô phỏng vào phí dịch vụ ADORA.</p>
    <details><summary>Giả định, nguồn & giới hạn</summary><ul>{value.warnings.map(w => <li key={w}>{planningNotice(w)}</li>)}</ul><p>ISO: {value.request.start_date}</p><p>{value.discovery_version} · {value.transport_version} · {value.version}</p></details>
    <a className="cxp04-dark-btn" href="#customer-journeys" onClick={() => {
      const account = document.querySelector<HTMLDetailsElement>("#customer-journeys > details");
      if (account) account.open = true;
      requestAnimationFrame(() => account?.querySelector("summary")?.focus({ preventScroll: true }));
    }}>Tiếp tục · Lưu & Travel Pack →</a>
  </section>;
}
