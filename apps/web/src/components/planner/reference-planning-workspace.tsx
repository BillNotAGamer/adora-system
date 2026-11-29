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
import { clock } from "@/lib/smart-travel";
import { travelDate, planningNotice } from "@/lib/travel-presentation";

const CLUSTERS = { hanoi: "Hà Nội", dalat: "Đà Lạt", "danang-hoian": "Đà Nẵng – Hội An" };
const AREAS: Record<string, string> = { hanoi: "Hà Nội", dalat: "Đà Lạt", danang: "Đà Nẵng", hoian: "Hội An", unresolved: "Chưa đủ tham chiếu" };
const INTERESTS = { culture: "Văn hoá & bảo tàng", nature: "Thiên nhiên & thư thái", discovery: "Khám phá mở" };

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
      if (!controller.signal.aborted) setError("Chưa thể xác thực dữ liệu tham chiếu. Kiểm tra dịch vụ demo cục bộ và thử lại. Không có địa điểm giả được thay thế.");
    } finally {
      if (pending.current === controller) { pending.current = null; setBusy(false); }
    }
  }

  return <main id="main-content" className="cxp04-root reference-root" data-reference-workspace>
    <header className="cxp04-topbar">
      <div className="cxp04-brand-group"><Link href="/" className="cxp04-brand">ADORA</Link><span className="cxp04-badge">Personal Journey Atelier</span></div>
      <Link href="/ai-planner" className="cxp04-top-link">← Không gian cảm hứng</Link>
    </header>
    <div className="reference-intro">
      <p className="cxp04-eyebrow">Địa điểm thực · Một hành trình để hình dung</p>
      <h1>Đi từ cảm hứng.<br /><em>Đến những nơi có thật.</em></h1>
      <p>Bản phác thảo từ nguồn dữ liệu Việt Nam đã lưu, dành cho ba vùng thí điểm. Chọn nhịp đi của bạn; mỗi điểm dừng đều có nguồn để đối chiếu.</p>
      <p className="reference-disclosure">{result?.mode === "live-ai" ? "Đề xuất AI đã kiểm tra danh tính nguồn; chưa xác minh tính khả thi." : "Bản xem trước theo quy tắc — không phải AI trực tiếp."} Nghiên cứu nội bộ, chưa được phép xuất bản thương mại. Không phải dịch vụ đặt chỗ.</p>
    </div>
    {!unified ? <CustomerJourneys /> : null}
    {unified ? <SmartTravelPanel key={referenceDraft.ownerId ?? "anonymous"} /> : null}
    <div className="reference-studio">
      {!unified ? <form className="reference-form" onSubmit={submit} aria-label="Sở thích hành trình">
        <p className="cxp04-eyebrow">01 · Chọn nhịp hành trình</p>
        <label htmlFor="ref-cluster">Vùng muốn khám phá</label>
        <select id="ref-cluster" value={input.cluster} onChange={e => change({ cluster: e.target.value as ReferenceRequest["cluster"] })}>
          {Object.entries(CLUSTERS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
        <div className="reference-fields">
          <div><label htmlFor="ref-days">Số ngày</label><input id="ref-days" type="number" min={1} max={7} required value={input.days} onChange={e => change({ days: Number(e.target.value) })} /></div>
          <div><label htmlFor="ref-travelers">Số người</label><input id="ref-travelers" type="number" min={1} max={12} required value={input.travelers} onChange={e => change({ travelers: Number(e.target.value) })} /></div>
        </div>
        <fieldset><legend>Điều bạn muốn tìm</legend>{Object.entries(INTERESTS).map(([key, label]) => <label className="reference-choice" key={key}>
          <input type="checkbox" checked={input.interests.includes(key as ReferenceRequest["interests"][number])} onChange={e => {
            const selected = key as ReferenceRequest["interests"][number];
            change({ interests: e.target.checked ? [...input.interests, selected] : input.interests.filter(i => i !== selected) });
          }} />{label}</label>)}
        </fieldset>
        <label htmlFor="ref-pace">Nhịp di chuyển</label>
        <select id="ref-pace" value={input.pace} onChange={e => change({ pace: e.target.value as ReferenceRequest["pace"] })}>
          <option value="slow">Chậm · tối đa 2 điểm/ngày</option><option value="balanced">Cân bằng · tối đa 3 điểm/ngày</option><option value="active">Năng động · tối đa 4 điểm/ngày</option>
        </select>
        <label htmlFor="ref-distance">Giới hạn nhóm điểm mỗi ngày (km đường thẳng)</label>
        <input id="ref-distance" type="number" min={1} max={30} required value={input.max_daily_geodesic_km} onChange={e => change({ max_daily_geodesic_km: Number(e.target.value) })} />
        <p className="reference-note">Không phải quãng đường hoặc thời gian đi bằng đường bộ. Sức chứa nhóm và cường độ hoạt động chưa xác minh.</p>
        <fieldset><legend>Chỉ đi khi đã xác minh?</legend>
          <label className="reference-choice"><input id="ref-access" type="checkbox" checked={input.require_verified_access} onChange={e => change({ require_verified_access: e.target.checked })} />Cần bảo đảm tiếp cận / khả năng vận động</label>
          <label className="reference-choice"><input id="ref-budget" type="checkbox" checked={input.require_verified_budget} onChange={e => change({ require_verified_budget: e.target.checked })} />Cần ngân sách được bảo đảm</label>
          <p className="reference-note">Dữ liệu chưa đáp ứng hai bảo đảm này. Nếu bắt buộc, chúng tôi sẽ dừng thay vì đoán.</p>
        </fieldset>
        <label htmlFor="ref-notes">Ghi chú riêng (tuỳ chọn)</label>
        <textarea id="ref-notes" maxLength={1000} rows={3} value={input.notes} onChange={e => change({ notes: e.target.value })} aria-describedby="ref-note-help" />
        <p id="ref-note-help" className="reference-note">Chỉ giữ trong phiên; bản theo quy tắc không diễn giải ghi chú. Không nhập thông tin nhạy cảm. Tải lại trang sẽ xoá bản nháp.</p>
        <button className="cxp04-primary-btn" type="submit" disabled={busy || !input.interests.length}>{busy ? "Đang đối chiếu nguồn…" : "Phác thảo từ địa điểm thực →"}</button>
        <p role="status" aria-live="polite">{busy ? "Đang kiểm tra tham chiếu cục bộ." : "Bản nháp ẩn danh, chỉ lưu trong bộ nhớ của thẻ này."}</p>
        {error ? <p role="alert" className="reference-warning">{error}</p> : null}
      </form> : null}
      <section id="smart-result" tabIndex={-1} className="reference-result" aria-label="Bản phác thảo" aria-busy={busy}>
        <p className="cxp04-eyebrow">02 · Những điểm dừng có nguồn</p>
        <h2 ref={heading} tabIndex={-1}>Một hành trình,<br /><em>với những điều còn để ngỏ.</em></h2>
        {!result ? <div className="reference-empty"><span aria-hidden="true">↗</span><p>Chọn vùng, sở thích và nhịp đi để mở bản phác thảo. Không có địa điểm nào được tạo ra để lấp chỗ trống.</p><p>Giờ mở cửa · Chi phí · Chỗ còn trống<br /><strong>Chưa biết — cần xác nhận trực tiếp.</strong></p></div> : <>
          {result.composition ? <CompositionSummary value={result.composition} /> : null}
          <p data-reference-summary role="status">{CLUSTERS[result.request.cluster]} · {result.request.days} ngày · {result.days.reduce((n, d) => n + d.visits.length, 0)} tham chiếu<br />{result.status === "complete" ? "Đủ điểm gợi ý — chưa xác minh tính khả thi" : result.status === "partial" ? "Bản phác thảo một phần — chưa đủ tham chiếu phù hợp" : "Không thể đáp ứng bảo đảm đã chọn"}</p>
          <aside className="reference-warning"><strong>Đọc trước khi lên đường</strong><p>Chưa xác minh giờ mở cửa, quyền tiếp cận, khả năng tiếp cận và việc đang hoạt động. Không có giá hoặc tồn chỗ trực tiếp. Xác nhận với đơn vị vận hành trước khi đi.</p></aside>
          {result.days.map(day => <article key={day.day} className="reference-day" data-reference-day={day.day}>
            <div className="reference-day-heading"><span>NGÀY {String(day.day).padStart(2, "0")}{result.composition ? ` / ${travelDate(result.composition.days[day.day - 1]!.date)}` : ""}</span><h3>{AREAS[day.area] ?? day.area}</h3></div>
            {result.composition ? <p className="day-allowance">Dự trù 60 phút nghỉ và ăn trưa; 35 phút mỗi chặng giữa các điểm. {day.day === 1 ? "Ngày đến dành thêm thời gian nhận hành trình." : ""} Các khoảng đệm là giả định, không phải lịch đường bộ đã xác minh.</p> : null}
            {!day.visits.length ? <p>Chưa đủ tham chiếu phù hợp. Ngày này được để mở.</p> : <ol>{day.visits.map(({ place, estimated_visit_minutes, geodesic_from_previous_km }) => <li key={place.id} data-reference-id={place.id}>
              <h4>{place.name}</h4><p>{estimated_visit_minutes} phút · ước tính lập kế hoạch, không phải lịch vận hành</p>
              {result.composition ? <><p>{result.composition.days[day.day - 1]?.visits.filter(v => v.reference_id === place.id).map(v => `${clock(v.start_minute)}–${clock(v.end_minute)} · khung dự kiến`).join("")}</p><button type="button" className="reference-text-button" data-exclude-activity onClick={() => setReferenceDraft(previous => ({ ...previous, compositionInput: { ...result.composition!.request, excluded_ids: [...(result.composition!.request.excluded_ids ?? []), place.id] }, result: null }))}>Đổi điểm này · loại khỏi lần ghép tiếp theo</button></> : null}
              {geodesic_from_previous_km !== null ? <p>{geodesic_from_previous_km} km đường thẳng từ điểm trước · không phải thời gian di chuyển</p> : null}
              <details><summary>Nguồn, toạ độ & giới hạn tin cậy</summary>
                <p>{place.latitude.toFixed(5)}, {place.longitude.toFixed(5)} · WGS84</p>
                <p>Vị trí nguồn / điểm đại diện ({place.geometry_method}), không phải lối vào đã xác minh.</p>
                <p>{place.quality}: {place.quality === "R1" ? "Hợp lệ về cấu trúc và địa lý; chưa xác minh độc lập." : `Chỉ xác minh trong phạm vi trường: ${place.evidence_fields.join(", ") || "xem bằng chứng"}. Không xác minh hoạt động.`} Không phải R3.</p>
                <ul>{place.evidence.map(source => <li key={source.source_id}><code>{source.source_id}</code><br />{source.dataset} · {source.snapshot}<br />Trường / nguồn: {source.provider_fields.join("; ") || "ở cấp bản ghi"}</li>)}</ul>
                {place.verification.map(item => <p key={item.artifact_sha256}>Phạm vi đối chiếu độc lập: {item.verified_fields.join(", ")} · {item.reviewed_at}. {item.uncertainty} <a href={item.url} target="_blank" rel="noreferrer">Bằng chứng ↗</a></p>)}
                <p>Giấy phép: {place.licenses.join("; ")}. Trùng nguồn hoặc dữ liệu dẫn xuất không phải bằng chứng độc lập.</p>
                <a href={place.source_url} target="_blank" rel="noreferrer">Đối chiếu nguồn ↗</a>
                <p>Giá: chưa biết · Giờ mở cửa: chưa biết · Chỗ còn trống: chưa biết.</p>
              </details>
            </li>)}</ol>}
          </article>)}
          <details className="reference-audit"><summary>Phương pháp, điều kiện & dấu vết kiểm tra</summary>
            <p>{result.batch} · Không thay đổi chất lượng dữ liệu gốc.</p><p><code>{result.manifest_sha256}</code></p>
            <p>{result.considered} thực thể được xét trong vùng; {result.eligible} ứng viên phù hợp sở thích. Số thực thể không phải số bản ghi nguồn.</p>
            <ul>{Object.entries(result.rejection_counts).map(([reason, count]) => <li key={reason}>{reason}: {count}</li>)}</ul>
            <ul>{result.warnings.map(warning => <li key={warning}>{planningNotice(warning)}</li>)}</ul>
            <p>© OpenStreetMap contributors (ODbL); Overture và nhà cung cấp theo giấy phép được ghi từng điểm. Chưa có quyền xuất bản / phân phối lại hỗn hợp được xác nhận.</p>
          </details>
          <p className="reference-note">Muốn thay đổi? Điều chỉnh lựa chọn bên cạnh rồi phác thảo lại. Tổng chi phí chưa biết; không có đặt chỗ. Lưu tài khoản cần xác nhận riêng.</p>
          <a href="#customer-journeys" className="reference-text-button" onClick={() => { const panel = document.querySelector<HTMLDetailsElement>('#customer-journeys > details'); if (panel) panel.open = true; }}>Lưu vào tài khoản / Hành trình của tôi ↑</a>
        </>}
      </section>
    </div>
    {unified ? <CustomerJourneys /> : null}
  </main>;
}
