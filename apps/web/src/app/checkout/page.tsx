"use client";

import { ArrowUpRight, CheckCircle2, FileText, Lock, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState, type FormEvent } from "react";

import "@/components/journey/v2-journey.css";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";
import { formatVnd } from "@/lib/concierge-v2";
import { sessionSchema, type Customer } from "@/lib/customer-contract";
import { travelDate } from "@/lib/travel-presentation";

interface QuoteView {
  quote: string;
  journey_title: string;
  claims: {
    quote_id: string;
    journey_id: string;
    journey_revision: number;
    sku: string;
    amount_vnd: number;
    expires_unix: number;
  };
  service: {
    name: string;
    description: string;
    amount_vnd: number;
    exclusions: string;
  };
}

interface SavedJourneySummary {
  id: string;
  title: string;
  revision: number;
  updated_at: string;
}

const UUID_RE = /^[0-9a-f-]{36}$/i;

function CheckoutStartInner() {
  const router = useRouter();
  const params = useSearchParams();
  const journeyIdParam = params.get("journey");
  const validJourneyId =
    journeyIdParam && UUID_RE.test(journeyIdParam) ? journeyIdParam : null;

  const [customer, setCustomer] = useState<Customer | null>(null);
  const [savedJourneys, setSavedJourneys] = useState<SavedJourneySummary[]>([]);
  const [selectedJourneyId, setSelectedJourneyId] = useState<string | null>(validJourneyId);
  const [quote, setQuote] = useState<QuoteView | null>(null);
  const [confirmOrder, setConfirmOrder] = useState(false);
  const [loading, setLoading] = useState(true);
  const [quoting, setQuoting] = useState(false);
  const [creating, setCreating] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [authBusy, setAuthBusy] = useState(false);

  const fetchQuoteFor = async (cust: Customer, jId: string) => {
    setQuoting(true);
    setErrorMsg("");
    setQuote(null);
    setConfirmOrder(false);
    try {
      const resp = await fetch("/api/customer?resource=commerce&action=quotes", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Adora-Expected-Customer": cust.id,
        },
        body: JSON.stringify({ journey_id: jId, sku: "ADORA-PLANNING-DEMO" }),
      });
      if (!resp.ok) {
        throw new Error(
          resp.status === 404
            ? "Không tìm thấy Hành trình đã lưu thuộc tài khoản của bạn."
            : "Không thể tạo báo giá từ máy chủ ADORA. Vui lòng thử lại.",
        );
      }
      setQuote((await resp.json()) as QuoteView);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Tạo báo giá thất bại.");
    } finally {
      setQuoting(false);
    }
  };

  const hydrate = async () => {
    setLoading(true);
    setErrorMsg("");
    try {
      const authResp = await fetch("/api/customer", { cache: "no-store" });
      if (!authResp.ok) {
        setCustomer(null);
        return;
      }
      const parsed = sessionSchema.parse(await authResp.json());
      let user = parsed.user;
      if (!user && parsed.can_restore) {
        const ref = await fetch("/api/customer", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action: "restore" }),
        });
        if (ref.ok) user = sessionSchema.parse(await ref.json()).user;
      }
      setCustomer(user);
      if (!user) return;

      const jResp = await fetch("/api/customer?resource=journeys", {
        cache: "no-store",
        headers: { "X-Adora-Expected-Customer": user.id },
      });
      if (jResp.ok) {
        const list = (await jResp.json()) as SavedJourneySummary[];
        setSavedJourneys(list);
        const targetId = validJourneyId ?? list[0]?.id ?? null;
        setSelectedJourneyId(targetId);
        if (targetId) {
          await fetchQuoteFor(user, targetId);
        }
      }
    } catch {
      setErrorMsg("Chưa thể kết nối dịch vụ Checkout ADORA.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void hydrate();
    }, 0);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [validJourneyId]);

  const handleSignIn = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setAuthBusy(true);
    setErrorMsg("");
    const data = new FormData(event.currentTarget);
    try {
      const resp = await fetch("/api/customer", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action: "login",
          email: String(data.get("email") ?? "").trim(),
          password: String(data.get("password") ?? ""),
        }),
      });
      if (!resp.ok) throw new Error("Đăng nhập không thành công. Kiểm tra email và mật khẩu.");
      await hydrate();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Đăng nhập thất bại.");
    } finally {
      setAuthBusy(false);
    }
  };

  const handleCreateOrder = async () => {
    if (!customer || !quote || !confirmOrder || creating) return;
    setCreating(true);
    setErrorMsg("");
    try {
      const idempotencyKey = `v2order_${quote.claims.quote_id.replace(/-/g, "")}`;
      const resp = await fetch("/api/customer?resource=commerce&action=orders", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Adora-Expected-Customer": customer.id,
        },
        body: JSON.stringify({
          quote: quote.quote,
          idempotency_key: idempotencyKey,
          confirm_demo_order: true,
        }),
      });
      if (!resp.ok) {
        throw new Error(
          resp.status === 409
            ? "Đơn hàng cho báo giá này đã tồn tại hoặc xung đột phiên bản."
            : "Không thể tạo đơn dịch vụ. Báo giá có thể đã hết hạn — hãy lấy báo giá mới.",
        );
      }
      const order = (await resp.json()) as { id: string };
      router.push(`/checkout/${order.id}`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Tạo đơn thất bại.");
    } finally {
      setCreating(false);
    }
  };

  const expiresAtIso = quote ? new Date(quote.claims.expires_unix * 1000).toLocaleTimeString("vi-VN") : null;

  return (
    <div className="v2j-page">
      <SiteHeader tone="solid" current="journey" />
      <main id="main-content" className="v2j-container py-12 sm:py-16" data-v2j-checkout-start>
        <div className="v2j-steps-bar">
          <div className="v2j-step-item" data-state="done">
            <span className="v2j-step-num">1</span>
            <span>Hành trình đã lưu</span>
          </div>
          <div className="v2j-step-item" data-state="active">
            <span className="v2j-step-num">2</span>
            <span>Báo giá & Xác nhận</span>
          </div>
          <div className="v2j-step-item" data-state="pending">
            <span className="v2j-step-num">3</span>
            <span>Thanh toán Demo</span>
          </div>
          <div className="v2j-step-item" data-state="pending">
            <span className="v2j-step-num">4</span>
            <span>Travel Dossier</span>
          </div>
        </div>

        <div className="mt-8 flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="v2j-eyebrow v2j-eyebrow--sage">Checkout Dịch vụ ADORA · Mô phỏng</p>
            <h1 className="v2j-serif mt-2 text-[clamp(2.2rem,4.8vw,3.8rem)] leading-[1.0]">
              Xác nhận Hồ sơ Travel Dossier.
            </h1>
          </div>
          <span className="v2j-pill v2j-pill--discovery">DEMO — KHÔNG THU TIỀN THẬT</span>
        </div>

        {errorMsg ? (
          <div className="v2j-alert v2j-alert--error mt-6" role="alert" data-v2j-checkout-error>
            {errorMsg}
          </div>
        ) : null}

        {loading ? (
          <div className="v2j-dossier-card v2j-dossier-card--ivory mt-8">
            <p className="text-sm text-[var(--v2j-ink-muted)]">Đang xác thực phiên và tải báo giá…</p>
          </div>
        ) : !customer ? (
          <section className="v2j-dossier-card mt-8 max-w-lg">
            <p className="v2j-eyebrow v2j-eyebrow--sage">Yêu cầu đăng nhập</p>
            <h2 className="v2j-serif mt-2 text-2xl">Đăng nhập để tạo báo giá cho hành trình của bạn</h2>
            <form onSubmit={handleSignIn} className="mt-5 grid gap-3">
              <div className="v2j-field">
                <label htmlFor="co-email">Email</label>
                <input id="co-email" name="email" type="email" required autoComplete="username" />
              </div>
              <div className="v2j-field">
                <label htmlFor="co-pass">Mật khẩu</label>
                <input
                  id="co-pass"
                  name="password"
                  type="password"
                  required
                  autoComplete="current-password"
                />
              </div>
              <button type="submit" className="v2j-btn-primary mt-2" disabled={authBusy}>
                <Lock className="size-4" aria-hidden="true" />
                {authBusy ? "Đang xác thực…" : "Đăng nhập & Tiếp tục"}
              </button>
            </form>
          </section>
        ) : (
          <div className="mt-8 grid gap-8 lg:grid-cols-[minmax(0,1.4fr)_minmax(19rem,0.8fr)]">
            <div className="grid gap-6">
              {/* Saved Journey Selector if multiple */}
              <section className="v2j-dossier-card">
                <p className="v2j-eyebrow v2j-eyebrow--sage">Hành trình áp dụng</p>
                {savedJourneys.length === 0 ? (
                  <div className="mt-3">
                    <p className="text-sm text-[var(--v2j-ink-muted)]">
                      Bạn chưa có Hành trình đã lưu nào trong tài khoản. Hãy lưu hành trình từ Workspace trước khi checkout.
                    </p>
                    <Link href="/journey" className="v2j-btn-primary mt-4">
                      Quay lại Không gian Hành trình
                    </Link>
                  </div>
                ) : (
                  <div className="mt-3 grid gap-3">
                    <div className="v2j-field">
                      <label htmlFor="co-journey-select">Chọn hành trình đã lưu</label>
                      <select
                        id="co-journey-select"
                        value={selectedJourneyId ?? ""}
                        disabled={quoting || creating}
                        onChange={(e) => {
                          setSelectedJourneyId(e.target.value);
                          if (e.target.value) void fetchQuoteFor(customer, e.target.value);
                        }}
                      >
                        {savedJourneys.map((sj) => (
                          <option key={sj.id} value={sj.id}>
                            {sj.title} (Phiên bản #{sj.revision} · {travelDate(sj.updated_at.slice(0, 10))})
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>
                )}
              </section>

              {/* Server-Authoritative Signed Quote */}
              {quoting ? (
                <div className="v2j-dossier-card v2j-dossier-card--ivory">
                  <p className="text-sm text-[var(--v2j-ink-muted)]">
                    Đang yêu cầu báo giá có chữ ký từ máy chủ ADORA…
                  </p>
                </div>
              ) : quote ? (
                <section className="v2j-dossier-card v2j-panel-enter" data-v2j-quote-panel>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="v2j-eyebrow v2j-eyebrow--sage">Báo giá có chữ ký máy chủ</p>
                    <span className="v2j-pill v2j-pill--pilot">
                      Hiệu lực đến {expiresAtIso}
                    </span>
                  </div>
                  <h2 className="v2j-serif mt-2 text-3xl">{quote.service.name}</h2>
                  <p className="mt-2 text-sm leading-6 text-[var(--v2j-ink-muted)]">
                    {quote.service.description}
                  </p>

                  <div className="mt-5 grid gap-3 border-y border-[var(--v2j-hairline)] py-4 text-sm">
                    <div className="flex items-center justify-between gap-3">
                      <span>Hành trình đính kèm</span>
                      <strong>
                        {quote.journey_title} (#{quote.claims.journey_revision})
                      </strong>
                    </div>
                    <div className="flex items-center justify-between gap-3">
                      <span>Mã dịch vụ ADORA</span>
                      <code>{quote.claims.sku}</code>
                    </div>
                    <div className="flex items-center justify-between gap-3">
                      <span>Số tiền thanh toán mô phỏng</span>
                      <span
                        className="v2j-serif text-3xl font-bold text-[var(--v2j-forest)]"
                        data-v2j-quote-amount
                      >
                        {formatVnd(quote.claims.amount_vnd)}
                      </span>
                    </div>
                  </div>

                  <div className="v2j-alert mt-4">
                    <strong>Phạm vi không bao gồm:</strong> {quote.service.exclusions} Chi phí vé máy bay, xe khách mô phỏng và lưu trú <em>không</em> nằm trong đơn này.
                  </div>

                  <label className="mt-5 flex items-start gap-3 text-sm leading-6">
                    <input
                      type="checkbox"
                      checked={confirmOrder}
                      onChange={(e) => setConfirmOrder(e.target.checked)}
                      data-v2j-checkout-confirm
                      className="mt-1 size-4 accent-[var(--v2j-forest)]"
                    />
                    <span>
                      Tôi xác nhận tạo đơn dịch vụ <strong>{formatVnd(quote.claims.amount_vnd)}</strong> (mô phỏng nội bộ, không thu tiền thật, không xuất vé hãng hay hoá đơn thuế).
                    </span>
                  </label>

                  <div className="mt-6 flex flex-wrap gap-3">
                    <button
                      type="button"
                      className="v2j-btn-primary"
                      disabled={!confirmOrder || creating}
                      onClick={handleCreateOrder}
                      data-v2j-create-order-btn
                    >
                      <CheckCircle2 className="size-4" aria-hidden="true" />
                      {creating ? "Đang tạo đơn…" : "Tạo đơn & Chuyển sang Thanh toán Demo"}
                      <ArrowUpRight className="size-4" aria-hidden="true" />
                    </button>
                    {selectedJourneyId ? (
                      <button
                        type="button"
                        className="v2j-btn-secondary"
                        disabled={quoting || creating}
                        onClick={() => void fetchQuoteFor(customer, selectedJourneyId)}
                      >
                        Làm mới báo giá
                      </button>
                    ) : null}
                  </div>
                </section>
              ) : null}
            </div>

            {/* Right Assurance Sidebar */}
            <aside className="v2j-sidebar">
              <div className="v2j-dossier-card v2j-dossier-card--obsidian">
                <p className="v2j-eyebrow">Cam kết minh bạch ADORA</p>
                <ul className="mt-4 grid gap-3 text-xs leading-6 text-[#cfc8ba]">
                  <li className="flex gap-2">
                    <ShieldCheck className="mt-0.5 size-4 shrink-0 text-[var(--v2j-gold-bright)]" />
                    <span>Giá dịch vụ do máy chủ ADORA định giá cố định 100.000 đ — giao diện và AI không thể tự thay đổi.</span>
                  </li>
                  <li className="flex gap-2">
                    <FileText className="mt-0.5 size-4 shrink-0 text-[var(--v2j-gold-bright)]" />
                    <span>Sau khi hoàn tất thanh toán mô phỏng, bạn nhận ngay Hồ sơ Travel Dossier PDF bất biến gắn với phiên bản hành trình này.</span>
                  </li>
                </ul>
              </div>
            </aside>
          </div>
        )}
      </main>
      <SiteFooter />
    </div>
  );
}

export default function CheckoutStartPage() {
  return (
    <Suspense fallback={<div className="v2j-page" />}>
      <CheckoutStartInner />
    </Suspense>
  );
}
