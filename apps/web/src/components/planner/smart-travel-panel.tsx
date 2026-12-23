"use client";

import { useEffect, useRef, useState } from "react";
import { useConcierge } from "@/components/concierge/concierge-provider";
import { parseReferenceResult } from "@/lib/reference-planning";
import { INITIAL_SMART_REQUEST, INTENT_LABELS, discoveryCategory, discoverySchema, intentResponseSchema, rankedSchema, type Discovery, type Ranking, type SmartRequest } from "@/lib/smart-travel";
import { formatDemoVnd } from "@/lib/commerce-contract";
import { PLANNED_REGIONS, regionOf } from "@/lib/regions";
import { travelDate, travelTimestamp } from "@/lib/travel-presentation";

export function SmartTravelPanel() {
  const { referenceDraft, setReferenceDraft } = useConcierge();
  const input = referenceDraft.compositionInput ?? referenceDraft.result?.composition?.request ?? INITIAL_SMART_REQUEST;
  const [catalog, setCatalog] = useState<Discovery | null>(null);
  const [ranking, setRanking] = useState<Ranking | null>(null);
  const [province, setProvince] = useState("all");
  const [libraryOpen, setLibraryOpen] = useState(false);
  const [libraryPage, setLibraryPage] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [errorAction, setErrorAction] = useState<"recommend" | "compose" | null>(null);
  const [consent, setConsent] = useState(false);
  const [intentMode, setIntentMode] = useState("deterministic-preview");
  const controller = useRef<AbortController | null>(null);
  const results = useRef<HTMLDivElement>(null);
  const initialDestRef = useRef(input.destination_id);
  const setDraftRef = useRef(setReferenceDraft);
  useEffect(() => {
    initialDestRef.current = input.destination_id;
    setDraftRef.current = setReferenceDraft;
  }, [input.destination_id, setReferenceDraft]);
  useEffect(() => {
    const abort = new AbortController();
    void fetch("/api/smart-travel", { signal: abort.signal, cache: "no-store" })
      .then((r) => {
        if (!r.ok) throw new Error();
        return r.json();
      })
      .then((raw) => {
        const parsed = discoverySchema.parse(raw);
        setCatalog(parsed);
        const fallbackDest = parsed.entries.find((e) => e.cluster !== "discovery-only");
        if (fallbackDest && !parsed.entries.some((e) => e.id === initialDestRef.current)) {
          setDraftRef.current((previous) => ({
            ...previous,
            compositionInput: {
              ...(previous.compositionInput ?? INITIAL_SMART_REQUEST),
              destination_id: fallbackDest.id,
              configuration_sha256: null,
            },
          }));
        }
      })
      .catch(() => {
        if (!abort.signal.aborted) setError("Chưa tải được danh sách điểm đến.");
      });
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
        setLibraryOpen(false);
        if (consent) {
          const interpreted = intentResponseSchema.parse(raw);
          setRanking(interpreted.recommendation); setIntentMode(interpreted.mode);
          setReferenceDraft(previous => ({ ...previous, compositionInput: { ...input, intents: interpreted.effective_intents, configuration_sha256: null } }));
        } else { setRanking(rankedSchema.parse(raw)); setIntentMode("deterministic-preview"); }
        requestAnimationFrame(() => { results.current?.focus({ preventScroll: true }); results.current?.scrollIntoView({ behavior: "instant", block: "start" }); });
      } else {
        const result = parseReferenceResult(raw);
        setReferenceDraft(previous => ({ ...previous, input: result.request, result, compositionInput: input }));
        requestAnimationFrame(() => { const h = document.querySelector<HTMLElement>(".reference-result h2"); h?.focus(); h?.scrollIntoView({ behavior: "instant", block: "start" }); });
      }
    } catch { if (!abort.signal.aborted) { setErrorAction(action); setError("Chưa ghép được lựa chọn này. Hãy kiểm tra lại và thử lại; chưa có đặt chỗ nào được tạo."); } }
    finally { if (controller.current === abort) { controller.current = null; setBusy(false); } }
  }
  const entries = catalog?.entries.filter(e => province === "all" || e.province_code === province) ?? [];
  const visibleEntries = entries.slice(libraryPage * 9, (libraryPage + 1) * 9);
  const selected = ranking?.ranked.find(r => r.entry.id === input.destination_id);
  const recommended = ranking?.ranked.filter((r, i, all) => all.findIndex(a => (a.entry.cluster === "discovery-only" ? a.entry.province_code : a.entry.cluster) === (r.entry.cluster === "discovery-only" ? r.entry.province_code : r.entry.cluster)) === i).slice(0, 6) ?? [];
  const provinceName = (code: string) => catalog?.provinces.find(p => p.code === code)?.name ?? code;
  function chooseDestination(id: string) {
    change({ destination_id: id, transport_id: null, excluded_ids: [] });
    setLibraryOpen(false);
    requestAnimationFrame(() => { const section = document.querySelector<HTMLElement>("#smart-transport"); section?.focus({ preventScroll: true }); section?.scrollIntoView({ behavior: "instant", block: "start" }); });
  }
  return <div className="smart-survey" data-smart-workspace>
    <nav aria-label="Các phần hành trình"><ol className="smart-progress"><li><a href="#smart-survey">01 · Cảm hứng</a></li><li><a href="#smart-discovery">02 · Điểm đến</a></li><li><a href="#smart-transport">03 · Di chuyển</a></li><li><a href="#smart-result">04 · Lịch trình</a></li><li><a href="#customer-journeys">05 · Lưu hành trình</a></li></ol></nav>
    <form id="smart-survey" tabIndex={-1} onSubmit={e => { e.preventDefault(); void request("recommend"); }} aria-label="Khảo sát hành trình thông minh">
      <p className="cxp04-eyebrow">01 · Sở thích</p><h2>Bạn muốn mang về<br /><em>cảm giác nào?</em></h2>
      <fieldset disabled={busy}><legend>Sở thích · tối đa 5</legend><div className="smart-intents">{Object.entries(INTENT_LABELS).map(([key, label]) => <label key={key}><input type="checkbox" value={key} checked={input.intents.includes(key as SmartRequest["intents"][number])} onChange={e => {
        const intent = key as SmartRequest["intents"][number];
        if (e.target.checked && input.intents.length >= 5) return;
        change({ intents: e.target.checked ? [...input.intents, intent] : input.intents.filter(v => v !== intent) });
      }} />{label}</label>)}</div><p className="reference-note">Nhãn sở thích dựa trên loại địa điểm, không phải dịch vụ y tế hay bảo đảm phù hợp trẻ em.</p>
      <div className="reference-fields"><label>Nơi khởi hành<select id="smart-origin" value={input.origin} onChange={e => change({ origin: e.target.value as SmartRequest["origin"], transport_id: null })}><option value="SGN">TP. Hồ Chí Minh · SGN</option><option value="HAN">Hà Nội · HAN</option><option value="DAD">Đà Nẵng · DAD</option></select></label>
      <label>Ngày bắt đầu<input id="smart-date" type="date" required min="2026-01-01" max="2039-12-31" value={input.start_date} onChange={e => change({ start_date: e.target.value })} /></label>
      <label>Số ngày<input id="smart-days" type="number" min={2} max={7} value={input.days} onChange={e => change({ days: Number(e.target.value) })} /></label><label>Số người<input id="smart-travelers" type="number" min={1} max={12} value={input.travelers} onChange={e => change({ travelers: Number(e.target.value) })} /></label>
      <label>Nhịp đi<select id="smart-pace" value={input.pace} onChange={e => change({ pace: e.target.value as SmartRequest["pace"] })}><option value="slow">Thong thả</option><option value="balanced">Cân bằng</option><option value="active">Năng động</option></select></label>
      <label>Ưu tiên chi phí<select id="smart-budget" value={input.budget} onChange={e => change({ budget: e.target.value as SmartRequest["budget"], transport_id: null })}><option value="low">Chi phí vận chuyển thấp</option><option value="balanced">Cân bằng thời gian</option><option value="comfortable">Ưu tiên thời gian nghỉ</option></select></label></div>
      <p className="smart-date-summary" data-localized-date>Khởi hành {travelDate(input.start_date)} · {input.days} ngày / {input.days - 1} đêm · giờ Việt Nam (UTC+7)</p>
      <label className="reference-note smart-consent"><input type="checkbox" data-intent-consent checked={consent} onChange={e => setConsent(e.target.checked)} /><span>Tôi đồng ý gửi nhóm sở thích, số ngày, nhịp đi, mức ngân sách và số người tới dịch vụ AI bên ngoài để hiểu nhu cầu. Không gửi tài khoản, vị trí, ghi chú hay dữ liệu điểm đến. Bỏ chọn vẫn nhận được gợi ý.</span></label>
      {!input.intents.length ? <p role="status">Chọn ít nhất một sở thích để nhận gợi ý.</p> : null}
      {error && errorAction === "recommend" ? <p role="alert" className="reference-warning">{error}</p> : null}
      <button className="cxp04-dark-btn" type="submit" disabled={!input.intents.length} data-smart-recommend>{busy ? "Đang tìm điểm đến…" : "Gợi ý điểm đến →"}</button></fieldset>
    </form>
    <div ref={results} id="smart-discovery" tabIndex={-1} className="smart-discovery" data-smart-discovery>
      <p className="cxp04-eyebrow">02 · Điểm đến</p><h2>Một nơi để đến.<br /><em>Một nhịp dành cho bạn.</em></h2>
      <p data-national-coverage>{catalog ? `${catalog.verified_source_identity_entries} / ${catalog.target} địa điểm · ${catalog.provinces.length} tỉnh, thành · lịch trình chi tiết tại ${PLANNED_REGIONS.length} vùng.` : "Đang tải điểm đến…"}</p>
      <p>Danh sách chưa đầy đủ và không phải xếp hạng. Hãy kiểm tra giờ mở cửa trước khi đi.</p>
      {ranking ? <div className="smart-cards">{recommended.map(r => <article key={r.entry.id} className={input.destination_id === r.entry.id ? "smart-card selected" : "smart-card"}>
        <button type="button" className="smart-choice" data-recommendation={r.entry.cluster} aria-pressed={input.destination_id === r.entry.id} onClick={() => chooseDestination(r.entry.id)}><span className="cxp04-eyebrow">{provinceName(r.entry.province_code)}</span><h3>{regionOf(r.entry.cluster)?.name ?? r.entry.name}</h3><p className="smart-editorial-line">{regionOf(r.entry.cluster)?.line ?? discoveryCategory(r.entry).description}</p><span className="smart-kind">{discoveryCategory(r.entry).label}</span><p>{r.entry.intent_tags.filter(t => input.intents.includes(t as SmartRequest["intents"][number])).map(t => INTENT_LABELS[t as keyof typeof INTENT_LABELS]).join(" · ") || "Khám phá mở"}</p><p>{r.entry.cluster === "discovery-only" ? "Chưa có lịch trình chi tiết" : `${input.days} ngày · có lịch trình và phương tiện mô phỏng`}</p><span className="smart-card-action">{r.entry.cluster === "discovery-only" ? "Xem thông tin ↗" : "So sánh di chuyển →"}</span></button>
        <details className="smart-ranking-details"><summary>Vì sao có gợi ý này?</summary><p>{r.entry.name} · {discoveryCategory(r.entry).description}</p><p>Phù hợp với sở thích bạn chọn và các tuyến đi hiện có. Đây không phải xếp hạng phổ biến.</p><details><summary>Cách chấm điểm</summary><p>{r.score} điểm · {r.reasons.join(" · ")}</p></details></details>
      </article>)}</div> : <p>Chọn sở thích để nhận gợi ý.</p>}
      <details className="smart-library" open={libraryOpen} onToggle={e => setLibraryOpen(e.currentTarget.open)}><summary>Thư viện điểm đến · {catalog?.verified_source_identity_entries ?? 0} địa điểm</summary>
      <p>Gồm địa điểm tham quan và khu dân cư. Chưa xác nhận giờ mở cửa hay lối vào.</p>
      <label htmlFor="smart-province">Lọc theo tỉnh, thành</label><select id="smart-province" value={province} onChange={e => { setProvince(e.target.value); setLibraryPage(0); setLibraryOpen(true); }}><option value="all">Tất cả tỉnh, thành · {catalog?.verified_source_identity_entries ?? 0} địa điểm</option>{catalog?.provinces.map(p => <option key={p.code} value={p.code}>{p.name} · {p.entry_count} địa điểm</option>)}</select>
      {!entries.length && catalog ? <p data-coverage-empty>ADORA chưa có địa điểm cho tỉnh, thành này.</p> : <div className="smart-cards compact">{visibleEntries.map(entry => <button type="button" className={input.destination_id === entry.id ? "smart-card selected" : "smart-card"} key={entry.id} aria-pressed={input.destination_id === entry.id} data-discovery-entry={entry.id} onClick={() => chooseDestination(entry.id)}><span className="smart-kind">{discoveryCategory(entry).label}</span><h3>{entry.name}</h3><p>{provinceName(entry.province_code)} · {entry.intent_tags.map(t => INTENT_LABELS[t as keyof typeof INTENT_LABELS] ?? t).join(" / ")}</p><p className="reference-note">{discoveryCategory(entry).description}</p></button>)}</div>}
      <div className="smart-library-pages" aria-label="Trang thư viện"><button type="button" className="reference-text-button" disabled={libraryPage === 0} onClick={() => setLibraryPage(p => p - 1)}>← Trước</button><span role="status">{entries.length ? `${libraryPage * 9 + 1}–${Math.min((libraryPage + 1) * 9, entries.length)} / ${entries.length}` : "0 địa điểm"}</span><button type="button" className="reference-text-button" disabled={(libraryPage + 1) * 9 >= entries.length} onClick={() => setLibraryPage(p => p + 1)}>Tiếp →</button></div>
      </details>
    </div>
    <div id="smart-transport" tabIndex={-1} className="smart-transport"><p className="cxp04-eyebrow">03 · Di chuyển</p><h2>So sánh trước khi chọn.</h2><p><strong>Phương tiện mô phỏng</strong> · Không phải vé, ghế hay giá của hãng. Thời gian là ước tính.</p>
      {catalog?.entries.filter(e => e.id === input.destination_id).map(e => <details key={e.id} data-selected-discovery-source><summary>Thông tin nguồn · {e.name}</summary><a href={e.source_url} target="_blank" rel="noreferrer">Xem nguồn dữ liệu</a><p>Giấy phép dữ liệu: {e.licenses.join(", ")} · ngày dữ liệu {e.snapshot}</p><p>{e.uncertainty}</p><p>Nhãn sở thích do ADORA gợi ý theo loại địa điểm. Dữ liệu chưa được cấp phép xuất bản thương mại.</p></details>)}
      {selected?.options.length ? <div className="smart-cards">{selected.options.map((o, i) => <label className="smart-card" key={o.id}><input type="radio" name="transport" checked={(input.transport_id ?? selected.options[0]?.id) === o.id} onChange={() => change({ transport_id: o.id })} /><h3>{o.mode === "flight" ? "Chuyến bay mô phỏng" : o.mode === "coach" ? "Xe khách mô phỏng" : "Không cần chặng liên tỉnh"}</h3><p className="smart-transport-clock">{travelTimestamp(o.departure)} → {travelTimestamp(o.arrival)}</p><p>{o.carrier} · {o.estimated_door_to_door_minutes} phút cho cả chặng (ước tính)</p><p>{formatDemoVnd(o.illustrative_fare_vnd)} / người / chiều · giá mô phỏng</p><p className="reference-note">{o.mode === "local" ? "Không cần chặng liên tỉnh" : `Chuyến thẳng · gồm khoảng ${o.estimated_door_to_door_minutes - o.estimated_minutes} phút chờ và đưa đón`}</p><p>{i === 0 ? "Hợp ưu tiên của bạn nhất." : "Lựa chọn khác."}</p></label>)}</div> : <p>Chưa có tuyến mô phỏng cho lựa chọn này. Hãy đổi điểm đến hoặc nơi khởi hành rồi nhận gợi ý lại.</p>}
      <label htmlFor="smart-mobility">Di chuyển tại chỗ<select id="smart-mobility" value={input.mobility} onChange={e => change({ mobility: e.target.value as SmartRequest["mobility"] })}><option value="car">Xe con · khoảng 4 người/xe</option><option value="minibus">Xe nhỏ · khoảng 8 người/xe</option></select></label>
      <p>ADORA gợi ý khu vực lưu trú, chưa có giá hay phòng trống. Giá di chuyển mô phỏng tách riêng với phí ADORA.</p>
      {input.excluded_ids?.length ? <p>{input.excluded_ids.length} điểm đã bỏ. <button type="button" onClick={() => change({ excluded_ids: [] })}>Khôi phục</button></p> : null}
      {catalog?.entries.find(e => e.id === input.destination_id)?.cluster === "discovery-only" ? <p data-discovery-only>Điểm này chưa có lịch trình chi tiết. Hãy chọn Hà Nội, Đà Lạt hoặc Đà Nẵng – Hội An.</p> : null}
      <button className="cxp04-dark-btn" type="button" data-smart-compose disabled={busy || !input.intents.length || catalog?.entries.find(e => e.id === input.destination_id)?.cluster === "discovery-only"} onClick={() => request("compose")}>Tạo lịch trình →</button>
    </div>
    <p role="status" aria-live="polite" data-intent-mode>{busy ? "Đang tạo gợi ý…" : intentMode === "live-ai-assisted-intent" ? "Trợ lý ADORA đã hỗ trợ hiểu sở thích của bạn." : <><span hidden aria-hidden="true">deterministic-preview</span>Gợi ý dựa trên sở thích bạn chọn.</>}</p>{error && errorAction !== "recommend" ? <p role="alert">{error}</p> : null}
  </div>;
}
