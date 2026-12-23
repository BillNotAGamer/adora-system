"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useConcierge } from "@/components/concierge/concierge-provider";
import { parseReferenceResult, type ReferenceRequest } from "@/lib/reference-planning";
import "@/components/concierge/concierge-atelier.css";
import "./reference-planning.css";
import { CustomerJourneys } from "./customer-journeys";
import { SmartTravelPanel } from "./smart-travel-panel";
import { CompositionSummary } from "./composition-summary";
import { TicketStopNote } from "@/components/journey/ticket-costs";
import { PLANNED_REGIONS, placeLabel, regionOf } from "@/lib/regions";
import { clock } from "@/lib/smart-travel";
import { travelDate, planningNotice } from "@/lib/travel-presentation";

const areaName = (key: string) => (key === "unresolved" ? "Chưa đủ địa điểm" : (placeLabel(key) ?? key));
const INTERESTS = { culture: "Văn hóa & bảo tàng", nature: "Thiên nhiên & thư giãn", discovery: "Khám phá tự do" };

export function ReferencePlanningWorkspace({ unified = false }: { unified?: boolean }) {
  const { referenceDraft, setReferenceDraft } = useConcierge();
  const { input, result } = referenceDraft;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef<AbortController | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => () => { pending.current?.abort(); }, []);

  function change(patch: Partial<ReferenceRequest>) {
    pending.current?.abort(); pending.current = null;
    setBusy(false); setError("");
    setReferenceDraft(previous => ({ input: { ...previous.input, ...patch }, result: null }));
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (pending.current) return;
    const controller = new AbortController();
    pending.current = controller; setBusy(true); setError("");
    try {
      const response = await fetch("/api/reference-planning", { method: "POST",
        headers: { "Content-Type": "application/json" }, body: JSON.stringify(input), signal: controller.signal });
      if (!response.ok) throw new Error("preview_unavailable");
      const verified = parseReferenceResult(await response.json());
      if (JSON.stringify(verified.request) !== JSON.stringify({
        cluster: input.cluster, days: input.days, interests: input.interests, pace: input.pace,
        travelers: input.travelers, require_verified_access: input.require_verified_access,
        require_verified_budget: input.require_verified_budget, max_daily_geodesic_km: input.max_daily_geodesic_km,
        notes: input.notes,
      })) throw new Error("mismatched_request");
      if (controller.signal.aborted) return;
      setReferenceDraft(previous => ({ ...previous, result: verified }));
      requestAnimationFrame(() => { if (heading.current?.checkVisibility()) heading.current.focus(); });
    } catch {
      if (!controller.signal.aborted) setError("Chưa tạo được lịch trình. Vui lòng thử lại sau.");
    } finally {
      if (pending.current === controller) { pending.current = null; setBusy(false); }
    }
  }

  return <main id="main-content" className="cxp04-root reference-root" data-reference-workspace>
    <header className="cxp04-topbar">
      <div className="cxp04-brand-group"><Link href="/" className="cxp04-brand">ADORA</Link><span className="cxp04-badge">Trợ lý ADORA</span></div>
      <Link href="/ai-planner" className="cxp04-top-link">← Không gian cảm hứng</Link>
    </header>
    <div className="reference-intro">
      <p className="cxp04-eyebrow">Lịch trình từ địa điểm thật</p>
      <h1>Chọn cảm hứng,<br /><em>nhận lịch trình.</em></h1>
      <p>Gợi ý lịch trình cho {PLANNED_REGIONS.length} vùng, mỗi điểm dừng kèm nguồn tham khảo.</p>
      <p className="reference-disclosure">{result?.mode === "live-ai" ? "Gợi ý từ Trợ lý ADORA, chưa xác minh giờ mở cửa hay lối vào." : "Lịch trình gợi ý theo lựa chọn của bạn."} Đây không phải dịch vụ đặt chỗ.</p>
    </div>
    {!unified ? <CustomerJourneys /> : null}
    {unified ? <SmartTravelPanel key={referenceDraft.ownerId ?? "anonymous"} /> : null}
    <div className="reference-studio">
      {!unified ? <form className="reference-form" onSubmit={submit} aria-label="Sở thích hành trình">
        <p className="cxp04-eyebrow">01 · Chọn nhịp hành trình</p>
        <label htmlFor="ref-cluster">Nơi muốn khám phá</label>
        <select id="ref-cluster" value={input.cluster} onChange={e => change({ cluster: e.target.value as ReferenceRequest["cluster"] })}>
          {PLANNED_REGIONS.map(({ key, name }) => <option key={key} value={key}>{name}</option>)}
        </select>
        <div className="reference-fields">
          <div><label htmlFor="ref-days">Số ngày</label><input id="ref-days" type="number" min={1} max={7} required value={input.days} onChange={e => change({ days: Number(e.target.value) })} /></div>
          <div><label htmlFor="ref-travelers">Số người</label><input id="ref-travelers" type="number" min={1} max={12} required value={input.travelers} onChange={e => change({ travelers: Number(e.target.value) })} /></div>
        </div>
        <fieldset><legend>Sở thích</legend>{Object.entries(INTERESTS).map(([key, label]) => <label className="reference-choice" key={key}>
          <input type="checkbox" checked={input.interests.includes(key as ReferenceRequest["interests"][number])} onChange={e => {
            const selected = key as ReferenceRequest["interests"][number];
            change({ interests: e.target.checked ? [...input.interests, selected] : input.interests.filter(i => i !== selected) });
          }} />{label}</label>)}
        </fieldset>
        <label htmlFor="ref-pace">Nhịp di chuyển</label>
        <select id="ref-pace" value={input.pace} onChange={e => change({ pace: e.target.value as ReferenceRequest["pace"] })}>
          <option value="slow">Chậm · tối đa 2 điểm/ngày</option><option value="balanced">Cân bằng · tối đa 3 điểm/ngày</option><option value="active">Năng động · tối đa 4 điểm/ngày</option>
        </select>
        <label htmlFor="ref-distance">Khoảng cách tối đa mỗi ngày (km đường chim bay)</label>
        <input id="ref-distance" type="number" min={1} max={30} required value={input.max_daily_geodesic_km} onChange={e => change({ max_daily_geodesic_km: Number(e.target.value) })} />
        <p className="reference-note">Không phải quãng đường hay thời gian đi đường bộ. Chưa xác minh sức chứa và cường độ hoạt động.</p>
        <fieldset><legend>Yêu cầu bắt buộc</legend>
          <label className="reference-choice"><input id="ref-access" type="checkbox" checked={input.require_verified_access} onChange={e => change({ require_verified_access: e.target.checked })} />Cần bảo đảm lối đi cho người hạn chế vận động</label>
          <label className="reference-choice"><input id="ref-budget" type="checkbox" checked={input.require_verified_budget} onChange={e => change({ require_verified_budget: e.target.checked })} />Cần bảo đảm về giá</label>
          <p className="reference-note">ADORA chưa bảo đảm được hai điều này. Nếu bạn chọn, lịch trình sẽ không được tạo.</p>
        </fieldset>
        <label htmlFor="ref-notes">Ghi chú riêng (tùy chọn)</label>
        <textarea id="ref-notes" maxLength={1000} rows={3} value={input.notes} onChange={e => change({ notes: e.target.value })} aria-describedby="ref-note-help" />
        <p id="ref-note-help" className="reference-note">Ghi chú chưa được dùng để xếp lịch. Đừng nhập thông tin nhạy cảm; tải lại trang sẽ xóa bản nháp.</p>
        <button className="cxp04-primary-btn" type="submit" disabled={busy || !input.interests.length}>{busy ? "Đang tạo lịch trình…" : "Tạo lịch trình →"}</button>
        <p role="status" aria-live="polite">{busy ? "Đang xếp các điểm dừng." : "Bản nháp chưa lưu, chỉ giữ trong tab này."}</p>
        {error ? <p role="alert" className="reference-warning">{error}</p> : null}
      </form> : null}
      <section id="smart-result" tabIndex={-1} className="reference-result" aria-label="Lịch trình gợi ý" aria-busy={busy}>
        <p className="cxp04-eyebrow">02 · Lịch trình</p>
        <h2 ref={heading} tabIndex={-1}>Lịch trình<br /><em>của bạn.</em></h2>
        {!result ? <div className="reference-empty"><span aria-hidden="true">↗</span><p>Chọn nơi đến, sở thích và nhịp đi để xem lịch trình.</p><p>Giờ mở cửa · Chi phí · Chỗ còn trống<br /><strong>Chưa biết — cần xác nhận trực tiếp.</strong></p></div> : <>
          {result.composition ? <CompositionSummary value={result.composition} /> : null}
          <p data-reference-summary role="status">{regionOf(result.request.cluster)?.name ?? result.request.cluster} · {result.request.days} ngày · {result.days.reduce((n, d) => n + d.visits.length, 0)} tham chiếu<br />{result.status === "complete" ? "Đủ điểm gợi ý" : result.status === "partial" ? "Lịch trình một phần — chưa đủ địa điểm phù hợp" : "Không thể đáp ứng yêu cầu bắt buộc đã chọn"}</p>
          <aside className="reference-warning"><strong>Đọc trước khi lên đường</strong><p>Giá vé và giờ mở cửa có thể thay đổi. Lối vào, lối đi hỗ trợ vận động và chỗ trống chưa được xác minh. Hãy hỏi nơi tham quan trước khi đi.</p></aside>
          {result.days.map(day => <article key={day.day} className="reference-day" data-reference-day={day.day}>
            <div className="reference-day-heading"><span>NGÀY {String(day.day).padStart(2, "0")}{result.composition ? ` / ${travelDate(result.composition.days[day.day - 1]!.date)}` : ""}</span><h3>{areaName(day.area)}</h3></div>
            {result.composition ? <p className="day-allowance">Đã chừa 60 phút nghỉ trưa và 35 phút giữa các điểm. {day.day === 1 ? "Ngày đến có thêm thời gian ổn định chỗ ở." : ""} Đây là ước tính, chưa theo đường thực tế.</p> : null}
            {!day.visits.length ? <p>Chưa đủ địa điểm phù hợp cho ngày này.</p> : <ol>{day.visits.map(({ place, estimated_visit_minutes, geodesic_from_previous_km }) => <li key={place.id} data-reference-id={place.id}>
              <h4>{place.name}</h4><p>Tham quan khoảng {estimated_visit_minutes} phút (ước tính)</p>
              {result.composition ? <><p>{result.composition.days[day.day - 1]?.visits.filter(v => v.reference_id === place.id).map(v => `${clock(v.start_minute)}–${clock(v.end_minute)} · khung dự kiến`).join("")}</p><button type="button" className="reference-text-button" data-exclude-activity onClick={() => setReferenceDraft(previous => ({ ...previous, compositionInput: { ...result.composition!.request, excluded_ids: [...(result.composition!.request.excluded_ids ?? []), place.id] }, result: null }))}>Bỏ điểm này</button></> : null}
              <TicketStopNote stop={result.composition?.tickets?.stops.find(stop => stop.day === day.day && stop.reference_id === place.id)} />
              {geodesic_from_previous_km !== null ? <p>{geodesic_from_previous_km} km đường chim bay từ điểm trước, không phải quãng đường bộ</p> : null}
              <details><summary>Nguồn và lưu ý</summary>
                <p>{place.latitude.toFixed(5)}, {place.longitude.toFixed(5)}</p>
                <p>Vị trí đại diện, không phải lối vào đã xác minh.</p>
                <p>{place.quality === "R1" ? "Dữ liệu địa lý chưa được xác minh độc lập." : "Mới xác minh một phần thông tin, chưa xác nhận đang hoạt động."}</p>
                <ul>{place.evidence.map(source => <li key={source.source_id}>{source.dataset} · {source.snapshot}</li>)}</ul>
                {place.verification.map(item => <p key={item.artifact_sha256}>Đã đối chiếu thêm ngày {item.reviewed_at}. {item.uncertainty} <a href={item.url} target="_blank" rel="noreferrer">Xem bằng chứng ↗</a></p>)}
                <p>Giấy phép dữ liệu: {place.licenses.join("; ")}.</p>
                <a href={place.source_url} target="_blank" rel="noreferrer">Xem nguồn ↗</a>
                <p>{result.composition?.tickets ? "" : "Giá vé và giờ mở cửa: chưa có trong lịch trình này. "}Chỗ còn trống: chưa biết.</p>
              </details>
            </li>)}</ol>}
          </article>)}
          <details className="reference-audit"><summary>Cách tạo lịch trình và nguồn dữ liệu</summary>
            <p>ADORA đã xét {result.considered} địa điểm trong khu vực, {result.eligible} địa điểm hợp sở thích của bạn.</p>
            <ul>{result.warnings.map(warning => <li key={warning}>{planningNotice(warning)}</li>)}</ul>
            <p>Dữ liệu © OpenStreetMap contributors (ODbL), Overture và các nhà cung cấp ghi ở từng điểm. Dữ liệu tham khảo, chưa được cấp phép xuất bản thương mại.</p>
          </details>
          <p className="reference-note">Muốn thay đổi? Chỉnh lựa chọn rồi tạo lại. Chưa có tổng chi phí và chưa đặt chỗ.</p>
          <a href="#customer-journeys" className="reference-text-button" onClick={() => { const panel = document.querySelector<HTMLDetailsElement>('#customer-journeys > details'); if (panel) panel.open = true; }}>Lưu hành trình {unified ? "↓" : "↑"}</a>
        </>}
      </section>
    </div>
    {unified ? <CustomerJourneys /> : null}
  </main>;
}
