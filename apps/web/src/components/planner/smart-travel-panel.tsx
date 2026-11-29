"use client";

import { useEffect, useRef, useState } from "react";
import { useConcierge } from "@/components/concierge/concierge-provider";
import { parseReferenceResult } from "@/lib/reference-planning";
import { INITIAL_SMART_REQUEST, INTENT_LABELS, discoverySchema, intentResponseSchema, rankedSchema, type Discovery, type Ranking, type SmartRequest } from "@/lib/smart-travel";
import { formatDemoVnd } from "@/lib/commerce-contract";

export function SmartTravelPanel() {
  const { referenceDraft, setReferenceDraft } = useConcierge();
  const input = referenceDraft.compositionInput ?? referenceDraft.result?.composition?.request ?? INITIAL_SMART_REQUEST;
  const [catalog, setCatalog] = useState<Discovery | null>(null);
  const [ranking, setRanking] = useState<Ranking | null>(null);
  const [province, setProvince] = useState("all");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [consent, setConsent] = useState(false);
  const [intentMode, setIntentMode] = useState("deterministic-preview");
  const controller = useRef<AbortController | null>(null);
  const results = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const abort = new AbortController();
    void fetch("/api/smart-travel", { signal: abort.signal, cache: "no-store" }).then(r => { if (!r.ok) throw new Error(); return r.json(); }).then(raw => setCatalog(discoverySchema.parse(raw))).catch(() => { if (!abort.signal.aborted) setError("Chưa đọc được danh mục có nguồn."); });
    return () => { abort.abort(); controller.current?.abort(); };
  }, []);
  useEffect(() => { controller.current?.abort(); }, [referenceDraft.ownerId]);
  function change(patch: Partial<SmartRequest>) {
    controller.current?.abort(); setBusy(false); setError("");
    if (Object.keys(patch).some(k => ["origin", "start_date", "days", "intents", "budget", "pace", "travelers"].includes(k))) { setRanking(null); setIntentMode("deterministic-preview"); }
    setReferenceDraft(previous => ({ ...previous, compositionInput: { ...input, ...patch, configuration_sha256: null }, result: null }));
  }
  async function request(action: "recommend" | "compose") {
    controller.current?.abort(); const abort = new AbortController(); controller.current = abort;
    setBusy(true); setError("");
    try {
      const response = await fetch(`/api/smart-travel?action=${action === "recommend" && consent ? "intent-recommend" : action}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(action === "recommend" && consent ? { survey: input, consent } : input), cache: "no-store", signal: abort.signal });
      if (!response.ok) throw new Error();
      const raw = await response.json();
      if (abort.signal.aborted) return;
      if (action === "recommend") {
        if (consent) {
          const interpreted = intentResponseSchema.parse(raw);
          setRanking(interpreted.recommendation); setIntentMode(interpreted.mode);
          setReferenceDraft(previous => ({ ...previous, compositionInput: { ...input, intents: interpreted.effective_intents, configuration_sha256: null } }));
        } else { setRanking(rankedSchema.parse(raw)); setIntentMode("deterministic-preview"); }
        requestAnimationFrame(() => results.current?.focus());
      } else {
        const result = parseReferenceResult(raw);
        setReferenceDraft(previous => ({ ...previous, input: result.request, result, compositionInput: input }));
        requestAnimationFrame(() => { const h = document.querySelector<HTMLElement>(".reference-result h2"); h?.focus(); h?.scrollIntoView({ behavior: "instant", block: "start" }); });
      }
    } catch { if (!abort.signal.aborted) setError("Không thể xác thực lựa chọn/nguồn hoặc tuyến chưa được mô phỏng. Không có địa điểm giả hay đặt chỗ nào được tạo."); }
    finally { if (controller.current === abort) { controller.current = null; setBusy(false); } }
  }
  const entries = catalog?.entries.filter(e => province === "all" || e.province_code === province) ?? [];
  const selected = ranking?.ranked.find(r => r.entry.id === input.destination_id);
  const recommended = ranking?.ranked.filter((r, i, all) => all.findIndex(a => (a.entry.cluster === "discovery-only" ? a.entry.province_code : a.entry.cluster) === (r.entry.cluster === "discovery-only" ? r.entry.province_code : r.entry.cluster)) === i).slice(0, 6) ?? [];
  return <div className="smart-survey" data-smart-workspace>
    <ol className="smart-progress" aria-label="Tiến trình"><li>01 · Cảm hứng</li><li>02 · Điểm đến</li><li>03 · Di chuyển</li><li>04 · Lịch trình</li><li>05 · Lưu & Travel Pack</li></ol>
    <form onSubmit={e => { e.preventDefault(); void request("recommend"); }} aria-label="Khảo sát hành trình thông minh">
      <p className="cxp04-eyebrow">01 · Hành trình bắt đầu từ bạn</p><h2>Bạn muốn mang về<br /><em>cảm giác nào?</em></h2>
      <fieldset disabled={busy}><legend>Sở thích · tối đa 5</legend><div className="smart-intents">{Object.entries(INTENT_LABELS).map(([key, label]) => <label key={key}><input type="checkbox" value={key} checked={input.intents.includes(key as SmartRequest["intents"][number])} onChange={e => {
        const intent = key as SmartRequest["intents"][number];
        if (e.target.checked && input.intents.length >= 5) return;
        change({ intents: e.target.checked ? [...input.intents, intent] : input.intents.filter(v => v !== intent) });
      }} />{label}</label>)}</div><p className="reference-note">Nhãn là suy luận biên tập từ loại địa điểm. Nghỉ dưỡng không phải điều trị y tế; ẩm thực/gia đình không bảo đảm nhà hàng hay phù hợp trẻ em.</p>
      <div className="reference-fields"><label>Nơi khởi hành<select id="smart-origin" value={input.origin} onChange={e => change({ origin: e.target.value as SmartRequest["origin"], transport_id: null })}><option value="SGN">TP. Hồ Chí Minh · SGN</option><option value="HAN">Hà Nội · HAN</option><option value="DAD">Đà Nẵng · DAD</option></select></label>
      <label>Ngày bắt đầu<input id="smart-date" type="date" required min="2026-01-01" max="2039-12-31" value={input.start_date} onChange={e => change({ start_date: e.target.value })} /></label>
      <label>Số ngày<input id="smart-days" type="number" min={2} max={7} value={input.days} onChange={e => change({ days: Number(e.target.value) })} /></label><label>Số người<input id="smart-travelers" type="number" min={1} max={12} value={input.travelers} onChange={e => change({ travelers: Number(e.target.value) })} /></label>
      <label>Nhịp đi<select id="smart-pace" value={input.pace} onChange={e => change({ pace: e.target.value as SmartRequest["pace"] })}><option value="slow">Thong thả</option><option value="balanced">Cân bằng</option><option value="active">Năng động</option></select></label>
      <label>Ưu tiên chi phí<select id="smart-budget" value={input.budget} onChange={e => change({ budget: e.target.value as SmartRequest["budget"], transport_id: null })}><option value="low">Chi phí vận chuyển thấp</option><option value="balanced">Cân bằng thời gian</option><option value="comfortable">Ưu tiên thời gian nghỉ</option></select></label></div>
      <label className="reference-note"><input type="checkbox" data-intent-consent checked={consent} onChange={e => setConsent(e.target.checked)} /> Tôi đồng ý gửi riêng nhóm sở thích, số ngày, nhịp đi, mức ngân sách và số người tới Gemini để diễn giải ý định. Không gửi tài khoản, vị trí, ghi chú hay dữ liệu điểm đến. Có thể dùng hoàn toàn cục bộ khi không chọn.</label>
      <button className="cxp04-dark-btn" type="submit" disabled={!input.intents.length} data-smart-recommend>Gợi ý điểm đến có nguồn →</button></fieldset>
    </form>
    <div ref={results} tabIndex={-1} className="smart-discovery" data-smart-discovery>
      <p className="cxp04-eyebrow">02 · Bản đồ cảm hứng Việt Nam</p><h2>34 địa phương.<br /><em>Dữ liệu được nói đúng.</em></h2>
      <p data-national-coverage>{catalog ? `${catalog.verified_source_identity_entries} / ${catalog.target} tham chiếu địa lý · 34 đơn vị COD · lịch trình sâu hiện có ở 3 cụm pilot.` : "Đang đối chiếu danh mục…"}</p>
      <p>Không phải xếp hạng phổ biến, không phải dữ liệu toàn quốc hoàn chỉnh. Nguồn có danh tính/toạ độ không đồng nghĩa được phép đặt chỗ, đang mở cửa hay đã được xác minh độc lập.</p>
      {ranking ? <div className="smart-cards">{recommended.map(r => <button type="button" key={r.entry.id} data-recommendation={r.entry.cluster} className={input.destination_id === r.entry.id ? "smart-card selected" : "smart-card"} onClick={() => change({ destination_id: r.entry.id, transport_id: null, excluded_ids: [] })}><span className="cxp04-eyebrow">{r.entry.cluster}</span><h3>{r.entry.name}</h3><p>{r.score} điểm theo quy tắc công khai</p><p>{r.reasons.join(" · ")}</p></button>)}</div> : <p>Hoàn thành khảo sát để xem lý do gợi ý minh bạch.</p>}
      <label htmlFor="smart-province">Khám phá theo tỉnh/thành</label><select id="smart-province" value={province} onChange={e => setProvince(e.target.value)}><option value="all">Tất cả 34 đơn vị · {catalog?.verified_source_identity_entries ?? 0} tham chiếu</option>{catalog?.provinces.map(p => <option key={p.code} value={p.code}>{p.name} · {p.code} · {p.entry_count}/5</option>)}</select>
      {!entries.length && catalog ? <p data-coverage-empty>Chưa có danh tính đủ bằng chứng cho địa phương này. Không suy diễn rằng nơi đây không có điểm du lịch.</p> : <div className="smart-cards compact">{entries.map(entry => <button type="button" className={input.destination_id === entry.id ? "smart-card selected" : "smart-card"} key={entry.id} data-discovery-entry={entry.id} onClick={() => change({ destination_id: entry.id, transport_id: null, excluded_ids: [] })}><h3>{entry.name}</h3><p>{entry.province_code} · {entry.quality} · {entry.intent_tags.map(t => INTENT_LABELS[t as keyof typeof INTENT_LABELS] ?? t).join(" / ")}</p><p className="reference-note">{entry.id} · nguồn và toạ độ tham chiếu; chưa R3</p></button>)}</div>}
    </div>
    <div className="smart-transport"><p className="cxp04-eyebrow">03 · Đến nơi, không vội</p><h2>So sánh trước khi chọn.</h2><p><strong>DEMO — NOT VALID FOR TRAVEL</strong> · Không có vé, ghế, giá hay nhà cung cấp xác nhận. Thời gian là giả định biên tập, không suy ra từ đường thẳng.</p>
      {catalog?.entries.filter(e => e.id === input.destination_id).map(e => <details key={e.id} data-selected-discovery-source><summary>Nguồn điểm đến đã chọn · {e.name}</summary><a href={e.source_url} target="_blank" rel="noreferrer">{e.id}</a><p>{e.latitude}, {e.longitude} · {e.province_code} · {e.quality}</p><p>{e.geometry_method} · {e.licenses.join(", ")} · snapshot {e.snapshot}</p><p>{e.uncertainty}</p><p>Nhãn sở thích là suy luận biên tập từ taxonomy. Chỉ nghiên cứu nội bộ, chưa có quyền xuất bản thương mại.</p></details>)}
      {selected?.options.length ? <div className="smart-cards">{selected.options.map((o, i) => <label className="smart-card" key={o.id}><input type="radio" name="transport" checked={(input.transport_id ?? selected.options[0]?.id) === o.id} onChange={() => change({ transport_id: o.id })} /><h3>{o.mode === "flight" ? "Chuyến bay mô phỏng" : o.mode === "coach" ? "Xe khách mô phỏng" : "Không cần chặng liên tỉnh"}</h3><p>{o.carrier} · {o.estimated_door_to_door_minutes} phút từ cửa đến cửa (ước tính)</p><p>{formatDemoVnd(o.illustrative_fare_vnd)} / người / chiều · giá minh hoạ</p><p>{i === 0 ? "Gợi ý theo ưu tiên chi phí/thời gian của bạn." : "Lựa chọn thay thế trong mạng mô phỏng."}</p></label>)}</div> : <p>Chưa có tuyến trong mạng được mô phỏng cho lựa chọn này. Gợi ý lại sau khi đổi điểm đến/điểm khởi hành; không thêm chuyến bay không tồn tại trong mô hình.</p>}
      <label htmlFor="smart-mobility">Di chuyển tại chỗ<select id="smart-mobility" value={input.mobility} onChange={e => change({ mobility: e.target.value as SmartRequest["mobility"] })}><option value="car">Nhóm xe con · ước tính 4 người/xe</option><option value="minibus">Nhóm xe nhỏ · ước tính 8 người/xe</option></select></label>
      <p>Chỗ ở được gợi ý theo khu vực quanh một địa điểm có nguồn; chưa biết giá phòng, tồn phòng hoặc vị trí lối vào. Giá vận chuyển minh hoạ tách biệt hoàn toàn phí ADORA.</p>
      {input.excluded_ids?.length ? <p>{input.excluded_ids.length} điểm đã loại. <button type="button" onClick={() => change({ excluded_ids: [] })}>Khôi phục lựa chọn hoạt động</button></p> : null}
      {catalog?.entries.find(e => e.id === input.destination_id)?.cluster === "discovery-only" ? <p data-discovery-only>Tham chiếu khám phá địa lý; chưa có dữ liệu lịch trình và vận chuyển đủ sâu. Chọn Hà Nội, Đà Lạt hoặc Đà Nẵng–Hội An để ghép chuyến đi.</p> : null}
      <button className="cxp04-dark-btn" type="button" data-smart-compose disabled={busy || !input.intents.length || catalog?.entries.find(e => e.id === input.destination_id)?.cluster === "discovery-only"} onClick={() => request("compose")}>Ghép hành trình tham chiếu →</button>
    </div>
    <p role="status" aria-live="polite" data-intent-mode>{busy ? "Đang đối chiếu nguồn và khung thời gian…" : intentMode === "live-ai-assisted-intent" ? "AI hỗ trợ diễn giải sở thích; danh tính và lịch trình do backend kiểm tra." : "deterministic-preview · Diễn giải và ghép lịch trình cục bộ; AI tắt hoặc không khả dụng."}</p>{error ? <p role="alert">{error}</p> : null}
  </div>;
}
