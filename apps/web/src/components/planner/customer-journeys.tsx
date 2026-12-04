"use client";

import { travelTimestamp, CLUSTER_STORIES } from "@/lib/travel-presentation";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { useConcierge } from "@/components/concierge/concierge-provider";
import { INITIAL_REFERENCE_DRAFT } from "@/lib/reference-session";
import { parseJourney, sessionSchema, type Customer, type Journey, type SaveJourney } from "@/lib/customer-contract";
import { ServiceCheckout } from "./service-checkout";

// Deduplicate Strict Mode / Activity restoration; no cached account, tokens or results.
let restoring: Promise<Customer | null> | null = null;
async function session() {
  const response = await fetch("/api/customer", { cache: "no-store" });
  if (!response.ok) throw new Error("Dịch vụ tài khoản cục bộ chưa sẵn sàng.");
  const state = sessionSchema.parse(await response.json());
  if (!state.user && state.can_restore) {
    const refreshed = await fetch("/api/customer", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action: "restore" }) });
    if (!refreshed.ok) return null;
    return sessionSchema.parse(await refreshed.json()).user;
  }
  return state.user;
}
function restore() {
  if (!restoring) restoring = session().finally(() => { restoring = null; });
  return restoring;
}

export function CustomerJourneys() {
  const { referenceDraft, setReferenceDraft } = useConcierge();
  const [customer, setCustomer] = useState<Customer | null>(null);
  const [rows, setRows] = useState<Journey[]>([]);
  const [opened, setOpened] = useState<Journey | null>(null);
  const [registering, setRegistering] = useState(false);
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [title, setTitle] = useState("Hành trình của tôi");
  const [confirmed, setConfirmed] = useState(false);
  const [deleting, setDeleting] = useState<string | null>(null);
  const [commerce, setCommerce] = useState<Journey | null | undefined>(undefined);
  const credentialsForm = useRef<HTMLFormElement>(null);
  const clearCredentials = useCallback(() => credentialsForm.current?.reset(), []);
  const mounted = useRef(false);
  const accountEpoch = useRef(0);
  const invalidateAccount = useCallback(() => { accountEpoch.current++; }, []);
  const accountChannel = useRef<BroadcastChannel | null>(null);
  const draftOwner = useRef(referenceDraft.ownerId);
  useEffect(() => { draftOwner.current = referenceDraft.ownerId; }, [referenceDraft.ownerId]);

  useEffect(() => {
    mounted.current = true;
    const epoch = accountEpoch.current;
    let active = true;
    void restore().then(async user => {
      if (!active || epoch !== accountEpoch.current) return;
      if (draftOwner.current && draftOwner.current !== user?.id) setReferenceDraft(INITIAL_REFERENCE_DRAFT);
      setCustomer(user); setReady(true);
      if (user) {
        const response = await fetch("/api/customer?resource=journeys", { cache: "no-store", headers: { "X-Adora-Expected-Customer": user.id } });
        if (active && epoch === accountEpoch.current && response.ok) {
          const items = await response.json();
          if (active && epoch === accountEpoch.current) setRows(items.map(parseJourney));
        }
      }
    }).catch(() => { if (active) { setReady(true); setMessage("Tài khoản cục bộ chưa sẵn sàng. Bạn vẫn có thể xem trước ẩn danh."); } });
    return () => {
      active = false; mounted.current = false; invalidateAccount(); setCommerce(undefined);
      clearCredentials();
      setCustomer(null); setRows([]); setOpened(null); setReady(false); setConfirmed(false); setTitle("Hành trình của tôi"); setDeleting(null);
    };
  }, [setReferenceDraft, clearCredentials, invalidateAccount]);

  useEffect(() => {
    if (typeof BroadcastChannel === "undefined") return;
    const channel = new BroadcastChannel("adora-customer-session");
    accountChannel.current = channel;
    channel.onmessage = () => {
      setCommerce(undefined);
      accountEpoch.current++;
      setCustomer(null); setRows([]); setOpened(null); setConfirmed(false); clearCredentials();
      setTitle("Hành trình của tôi"); setDeleting(null);
      setMessage("Tài khoản đã thay đổi ở thẻ khác. Hãy đăng nhập lại trước khi lưu.");
    };
    return () => { channel.close(); accountChannel.current = null; };
  }, [clearCredentials]);

  async function list(owner = customer?.id) {
    const epoch = accountEpoch.current;
    const response = await fetch("/api/customer?resource=journeys", { cache: "no-store", headers: { "X-Adora-Expected-Customer": owner ?? "" } });
    if (epoch !== accountEpoch.current || !mounted.current) return;
    if (response.status === 401) { expire(); return; }
    if (!response.ok) throw new Error("Không thể đọc hành trình đã lưu.");
    const items = await response.json();
    if (mounted.current && epoch === accountEpoch.current) setRows(items.map(parseJourney));
  }
  function expire() {
    setCommerce(undefined);
    accountEpoch.current++;
    setCustomer(null); setRows([]); setOpened(null); setConfirmed(false);
    setTitle("Hành trình của tôi"); setDeleting(null);
    if (draftOwner.current) setReferenceDraft(INITIAL_REFERENCE_DRAFT);
    setMessage("Phiên đã hết hạn. Đăng nhập lại để truy cập hành trình riêng.");
  }
  async function auth(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (busy) return;
    const values = new FormData(event.currentTarget);
    const epoch = accountEpoch.current;
    setBusy(true); setMessage(""); setConfirmed(false);
    try {
      const response = await fetch("/api/customer", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: registering ? "register" : "login", email: values.get("email"), password: values.get("password"),
          ...(registering ? { display_name: values.get("display_name") } : {}) }) });
      if (epoch !== accountEpoch.current || !mounted.current) return;
      if (!response.ok) throw new Error(response.status === 429 ? "Quá nhiều lần thử. Vui lòng đợi trước khi tiếp tục." : "Không thể đăng nhập. Kiểm tra thông tin hoặc thử lại sau.");
      credentialsForm.current?.reset();
      if (registering) { setRegistering(false); setMessage("Yêu cầu đã được tiếp nhận. Hãy đăng nhập để tiếp tục."); }
      else {
        const user = sessionSchema.parse(await response.json()).user;
        if (epoch !== accountEpoch.current || !mounted.current) return;
        if (draftOwner.current && draftOwner.current !== user?.id) setReferenceDraft(INITIAL_REFERENCE_DRAFT);
        setCustomer(user); setOpened(null); setRows([]); setCommerce(undefined); accountChannel.current?.postMessage("changed"); await list(user?.id);
        setMessage("Đã đăng nhập. Bản nháp chỉ được gắn tài khoản sau khi bạn xác nhận lưu.");
      }
    } catch (error) { setMessage(error instanceof Error ? error.message : "Yêu cầu chưa hoàn tất."); }
    finally { setBusy(false); }
  }
  async function logout() {
    const epoch = accountEpoch.current;
    setBusy(true);
    try {
      const response = await fetch("/api/customer", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action: "logout" }) });
      if (epoch !== accountEpoch.current || !mounted.current) return;
      if (!response.ok) throw new Error("Chưa thể kết thúc phiên. Hãy thử lại.");
      expire(); accountChannel.current?.postMessage("changed"); setMessage("Đã đăng xuất. Hành trình riêng đã được xoá khỏi giao diện.");
    } catch (error) { setMessage(String(error)); } finally { setBusy(false); }
  }
  async function save() {
    if (!customer || !confirmed || !referenceDraft.result) return;
    const result = referenceDraft.result;
    const epoch = accountEpoch.current;
    const body: SaveJourney = { title, request: result.request, proposal: { stops: result.days.flatMap(day => day.visits.map(visit => ({ reference_id: visit.place.id, day: day.day }))) },
      mode: result.mode ?? "deterministic-preview", manifest_sha256: result.manifest_sha256, receipt: result.generation_receipt ?? "",
      confirm_attach: true, revision: opened?.revision ?? 0, composition: result.composition?.request ?? null };
    setBusy(true); setMessage("");
    try {
      const response = await fetch(`/api/customer?resource=journeys${opened ? `&id=${opened.id}` : ""}`, {
        method: opened ? "PUT" : "POST", headers: { "Content-Type": "application/json", "X-Adora-Expected-Customer": customer.id }, body: JSON.stringify(body) });
      if (epoch !== accountEpoch.current || !mounted.current) return;
      if (response.status === 401) { expire(); return; }
      if (!response.ok) throw new Error(response.status === 409 ? "Hành trình đã thay đổi. Mở lại bản mới trước khi lưu." : "Chưa thể lưu. Hãy phác thảo lại để xác thực nguồn.");
      const journey = parseJourney(await response.json());
      if (epoch !== accountEpoch.current || !mounted.current) return;
      setOpened(journey); setConfirmed(false);
      setReferenceDraft({ input: journey.request, result: journey.result, ownerId: customer.id });
      await list(); setMessage("Đã lưu hành trình vào tài khoản.");
    } catch (error) { setMessage(String(error)); } finally { setBusy(false); }
  }
  async function open(identifier: string) {
    const epoch = accountEpoch.current;
    setBusy(true); setConfirmed(false);
    try {
      const response = await fetch(`/api/customer?resource=journeys&id=${identifier}`, { cache: "no-store", headers: { "X-Adora-Expected-Customer": customer?.id ?? "" } });
      if (epoch !== accountEpoch.current || !mounted.current) return;
      if (response.status === 401) { expire(); return; }
      if (!response.ok) throw new Error("Hành trình không khả dụng.");
      const journey = parseJourney(await response.json());
      if (epoch !== accountEpoch.current || !mounted.current) return;
      setOpened(journey); setTitle(journey.title);
      setReferenceDraft({ input: journey.request, result: journey.result, ownerId: customer?.id });
      setMessage(journey.result ? "Đã mở hành trình đã lưu; không gọi AI mới." : "Nguồn cũ hiện không khả dụng. Giữ nguyên dấu vết, không thay bằng địa điểm giả. Bạn có thể phác thảo lại.");
    } catch (error) { setMessage(String(error)); } finally { setBusy(false); }
  }
  async function remove(identifier: string) {
    const epoch = accountEpoch.current;
    setBusy(true);
    try {
      const response = await fetch(`/api/customer?resource=journeys&id=${identifier}`, { method: "DELETE", headers: { "X-Adora-Expected-Customer": customer?.id ?? "" } });
      if (epoch !== accountEpoch.current || !mounted.current) return;
      if (response.status === 401) { expire(); return; }
      if (!response.ok) throw new Error("Không thể xoá hành trình.");
      if (opened?.id === identifier) { setOpened(null); setReferenceDraft(INITIAL_REFERENCE_DRAFT); }
      await list(); setDeleting(null); setMessage("Đã xoá hành trình của bạn.");
    } catch (error) { setMessage(String(error)); } finally { setBusy(false); }
  }

  return <section id="customer-journeys" className="reference-account" aria-label="Tài khoản và hành trình riêng" data-customer-panel>
    <details open={Boolean(customer)}>
      <summary>{customer ? `${customer.display_name} · Hành trình của tôi` : "Giữ lại hành trình · Đăng nhập hoặc tạo tài khoản"}</summary>
      <p className="reference-note">Bạn có thể phác thảo ẩn danh. Đăng nhập để giữ hành trình trong tài khoản demo. Bản nháp ẩn danh chỉ nằm trong phiên này. Không đặt chỗ hay thu tiền thật; giao dịch sau đó chỉ là mô phỏng.</p>
      {!ready ? <p role="status">Đang kiểm tra phiên…</p> : !customer ? <>
        <form ref={credentialsForm} onSubmit={auth} className="reference-auth-form">
          <h2>{registering ? "Tạo tài khoản" : "Chào mừng trở lại"}</h2>
          <label>Email<input name="email" type="email" autoComplete="username" required maxLength={254} /></label>
          {registering ? <label>Tên hiển thị<input name="display_name" autoComplete="nickname" required maxLength={120} /></label> : null}
          <label>Mật khẩu<input name="password" type="password" autoComplete={registering ? "new-password" : "current-password"} required minLength={registering ? 12 : 1} maxLength={128} /></label>
          {registering ? <p className="reference-note">Ít nhất 12 ký tự, có chữ hoa, chữ thường, số và ký hiệu. Email chưa được xác minh; chưa có gửi email xác minh hoặc khôi phục mật khẩu.</p> : null}
          <button className="cxp04-dark-btn" disabled={busy} type="submit">{registering ? "Gửi yêu cầu tạo tài khoản" : "Đăng nhập"}</button>
          <button type="button" className="reference-text-button" disabled={busy} onClick={() => { credentialsForm.current?.reset(); setRegistering(!registering); setMessage(""); }}>{registering ? "Đã có tài khoản? Đăng nhập" : "Tạo tài khoản mới"}</button>
        </form>
      </> : <>
        <p data-customer-email>{customer.email} · {customer.email_verified ? "Email đã xác minh" : "Email chưa xác minh"}</p>
        <button type="button" className="reference-text-button" disabled={busy} onClick={logout}>Đăng xuất</button>
        <div className="reference-save-controls">
          <label>Tên hành trình<input id="journey-title" value={title} maxLength={120} onChange={e => { setTitle(e.target.value); setConfirmed(false); }} /></label>
          <label className="reference-choice"><input id="journey-confirm" type="checkbox" checked={confirmed} onChange={e => setConfirmed(e.target.checked)} />Tôi xác nhận lưu bản nháp này vào tài khoản {customer.email}.</label>
          <button data-save-journey className="cxp04-dark-btn" type="button" disabled={busy || !confirmed || !title.trim() || !referenceDraft.result?.generation_receipt || !referenceDraft.result.days.some(d => d.visits.length)} onClick={save}>{opened ? "Lưu thay đổi" : "Lưu hành trình"}</button>
          {opened ? <button type="button" className="reference-text-button" onClick={() => { setOpened(null); setConfirmed(false); setMessage("Lần lưu tiếp theo sẽ tạo một bản riêng."); }}>Lưu thành hành trình mới</button> : null}
        </div>
        <h2>Hành trình của tôi</h2>
        <button type="button" className="reference-text-button" data-my-orders onClick={() => setCommerce(null)}>Đơn hàng dịch vụ của tôi</button>
        {!rows.length ? <p data-journeys-empty>Chưa có hành trình đã lưu.</p> : <ul className="reference-saved-list">{rows.map(row => <li key={row.id} data-saved-journey={row.id}>
          <h3>{row.title}</h3><p>{CLUSTER_STORIES[row.request.cluster]?.name ?? row.request.cluster} · {row.request.days} ngày · phiên bản {row.revision} · {row.mode === "live-ai" ? "Đề xuất AI" : "Xem trước theo quy tắc"}</p>
          <p className="reference-note">{row.source_status === "available" ? "Nguồn tham chiếu khả dụng" : "Nguồn cũ hiện không khả dụng"}. Cập nhật {travelTimestamp(row.updated_at)}.</p>
          <button type="button" disabled={busy} className="reference-text-button" onClick={() => open(row.id)}>Mở hành trình</button>
          <button type="button" disabled={busy} className="reference-text-button" data-service-entry onClick={() => setCommerce(row)}>Dịch vụ lập kế hoạch ADORA (demo)</button>
          {deleting === row.id ? <><span>Xoá vĩnh viễn bản nháp này?</span><button type="button" disabled={busy} onClick={() => remove(row.id)}>Xác nhận xoá</button><button type="button" onClick={() => setDeleting(null)}>Huỷ</button></> : <button type="button" disabled={busy} className="reference-text-button" onClick={() => setDeleting(row.id)}>Xoá</button>}
        </li>)}</ul>}
        {commerce !== undefined ? <ServiceCheckout key={`${customer.id}-${commerce?.id ?? "orders"}-${commerce?.revision ?? 0}`} owner={customer.id} journey={commerce} onExpired={expire} /> : null}
      </>}
      <p role="status" aria-live="polite" data-customer-status>{message}</p>
    </details>
  </section>;
}
