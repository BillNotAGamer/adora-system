"use client";

import { travelDate, travelTimestamp, planningNotice } from "@/lib/travel-presentation";
import type { Composition } from "@/lib/smart-travel";
import { clock } from "@/lib/smart-travel";
import { placeLabel } from "@/lib/regions";
import { formatDemoVnd } from "@/lib/commerce-contract";
import { ticketHeadline } from "@/lib/visiting-info";

const LEG_LABELS: Record<string, string> = { "arrival transfer": "Chặng đón về khu lưu trú", "departure transfer": "Chặng ra điểm khởi hành", "inter-area transfer": "Chuyển giữa các khu vực", "accommodation-area to activity": "Từ khu lưu trú đến điểm tham quan", "between activity references": "Giữa các điểm tham quan" };

export function CompositionSummary({ value }: { value: Composition }) {
  const hubLabel = (id: string) => { const hub = value.hubs.find(h => h.id === id); return hub ? `${hub.name} (${hub.code})` : id; };
  return <section className="smart-composition" data-smart-composition aria-label="Tóm tắt lịch trình và di chuyển">
    <p className="cxp04-eyebrow">04 · {value.request.days} ngày / {value.request.days - 1} đêm</p>
    <h3>Tóm tắt lịch trình</h3><p>{travelDate(value.request.start_date)} · {value.request.travelers} người · giờ Việt Nam (UTC+7)</p>
    {[value.inbound, value.outbound].map((o, i) => o ? <div className="smart-route" key={`${i}-${o.id}`}><strong>{i === 0 ? "Lượt đến" : "Lượt về"} · {o.mode === "flight" ? "Chuyến bay mô phỏng" : o.mode === "coach" ? "Xe khách mô phỏng" : "Di chuyển tại chỗ"} · {o.carrier}</strong><p>{hubLabel(o.origin_hub)} → {hubLabel(o.destination_hub)}</p><p>{travelTimestamp(o.departure)} → {travelTimestamp(o.arrival)}</p><p>Tổng thời gian khoảng {o.estimated_door_to_door_minutes} phút · {formatDemoVnd(o.illustrative_fare_vnd)} / người (giá mô phỏng)</p></div> : null)}
    <p className="reference-warning"><strong>DEMO — NOT VALID FOR TRAVEL</strong><br />Thời gian, phương tiện và giá đều là mô phỏng, không phải vé hay xác nhận của hãng.</p>
    <details><summary>Sân bay tham khảo</summary><ul>{value.hubs.map(h => <li key={h.id}><a href={h.source_url} target="_blank" rel="noreferrer">{h.name} · {h.code}</a><p>Dữ liệu vị trí: {h.license}, ngày {h.observed}. Không xác nhận lịch khai thác hay tuyến bay.</p></li>)}</ul></details>
    <details><summary>Lưu trú và di chuyển tại chỗ</summary><p>{value.accommodation.label}</p><p>Chưa có giá phòng hay tình trạng phòng trống.</p><ul>{value.local_legs.map((leg, i) => <li key={i}>Ngày {leg.day} · {LEG_LABELS[leg.kind] ?? leg.kind} · {leg.estimated_minutes} phút · {formatDemoVnd(leg.illustrative_cost_vnd)} / nhóm · ước tính, chưa đo theo đường thực tế.</li>)}</ul></details>
    <div className="smart-time-summary">{value.days.map(day => <p key={day.day}>Ngày {day.day} · {travelDate(day.date)} · {placeLabel(day.area) ?? day.area}<br />Khung tham quan {clock(day.free_from_minute)}–{clock(day.free_until_minute)} · nghỉ khoảng {day.rest_minutes} phút · {day.visits.length} điểm</p>)}</div>
    <p><strong>{formatDemoVnd(value.estimated_transport_subtotal_vnd)}</strong> · di chuyển mô phỏng cho cả nhóm.</p><p>Vé tham quan: {value.tickets ? ticketHeadline(value.tickets) : "chưa biết"}. Chưa gồm phòng ở, ăn uống và phí dịch vụ ADORA.</p>
    <details><summary>Lưu ý về lịch trình</summary><ul>{value.warnings.map(w => <li key={w}>{planningNotice(w)}</li>)}</ul><time hidden aria-hidden="true" dateTime={value.request.start_date}>{value.request.start_date}</time></details>
    <a className="cxp04-dark-btn" href="#customer-journeys" onClick={() => {
      const account = document.querySelector<HTMLDetailsElement>("#customer-journeys > details");
      if (account) account.open = true;
      requestAnimationFrame(() => account?.querySelector("summary")?.focus({ preventScroll: true }));
    }}>Lưu hành trình →</a>
  </section>;
}
