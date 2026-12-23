"use client";

import { ArrowUpRight, CheckCircle2, FileText, Lock, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";

import "@/components/journey/v2-journey.css";
import { TicketCosts } from "@/components/journey/ticket-costs";
import { useCountdown } from "@/components/planner/vietqr-payment";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";
import { buildAuthHref, formatViDate } from "@/lib/account-client";
import { commercialCheckoutAccess, orderSchema, quoteSchema, type Quote } from "@/lib/commerce-contract";
import { formatVnd } from "@/lib/concierge-v2";
import type { Customer, Journey } from "@/lib/customer-contract";
import { customerFetch, readCustomerSession } from "@/lib/customer-session";
import type { TicketEstimate } from "@/lib/visiting-info";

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
  const [quote, setQuote] = useState<Quote | null>(null);
  const [tickets, setTickets] = useState<TicketEstimate | null>(null);
  const [confirmOrder, setConfirmOrder] = useState(false);
  const [loading, setLoading] = useState(true);
  const [quoting, setQuoting] = useState(false);
  const [creating, setCreating] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const submission = useRef(false);
  const latestJourney = useRef<string | null>(null);

  const fetchQuoteFor = async (cust: Customer, jId: string) => {
    setQuoting(true);
    setErrorMsg("");
    latestJourney.current = jId;
    setQuote(null);
    setTickets(null);
    setConfirmOrder(false);
    // Ticket costs come with the saved journey. They are information only: the fee is in the quote.
    void customerFetch(`/api/customer?resource=journeys&id=${encodeURIComponent(jId)}`, {}, cust.id)
      .then(async (resp) => (resp.ok ? ((await resp.json()) as Journey) : null))
      .then((journey) => {
        if (latestJourney.current === jId) setTickets(journey?.result?.composition?.tickets ?? null);
      })
      .catch(() => undefined);
    try {
      const resp = await customerFetch("/api/customer?resource=commerce&action=quotes", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          journey_id: jId, sku: "ADORA-PLANNING-DEMO",
          payment_mode: "sepay_commercial",
        }),
      }, cust.id);
      if (!resp.ok) {
        throw new Error(
          resp.status === 404
            ? "Không tìm thấy hành trình này trong tài khoản của bạn."
            : resp.status === 422
              ? "Hành trình này chưa có lịch trình đầy đủ. Hãy mở Không gian hành trình, hoàn tất và lưu lại trước khi lấy báo giá."
              : resp.status === 409
                ? "Hành trình này được lưu từ dữ liệu địa điểm cũ nên chưa thể báo giá. Bạn vẫn xem lại được. Hãy tạo hành trình mới để lấy báo giá."
              : resp.status === 403
                ? "Hãy xác minh email của tài khoản để lấy báo giá."
                : "Chưa tạo được báo giá. Vui lòng thử lại.",
        );
      }
      const value = quoteSchema.parse(await resp.json());
      if (value.claims.owner_id !== cust.id || value.claims.journey_id !== jId) {
        throw new Error("Báo giá không khớp tài khoản hoặc hành trình.");
      }
      if (latestJourney.current === jId) setQuote(value);
    } catch (err) {
      if (latestJourney.current === jId) {
        setErrorMsg(err instanceof Error ? err.message : "Chưa tạo được báo giá.");
      }
    } finally {
      if (latestJourney.current === jId) setQuoting(false);
    }
  };

  const hydrate = async () => {
    setLoading(true);
    setErrorMsg("");
    try {
      const session = await readCustomerSession();
      if (session.state === "unavailable") throw new Error("Checkout unavailable");
      const user = session.state === "member" ? session.user : null;
      setCustomer(user);
      if (!user) return;

      const jResp = await customerFetch("/api/customer?resource=journeys", {}, user.id);
      if (!jResp.ok) throw new Error("Checkout unavailable");
      const list = (await jResp.json()) as SavedJourneySummary[];
      setSavedJourneys(list);
      const targetId = validJourneyId ?? list[0]?.id ?? null;
      setSelectedJourneyId(targetId);
      if (targetId) await fetchQuoteFor(user, targetId);
    } catch {
      setErrorMsg("Chưa kết nối được trang thanh toán. Vui lòng thử lại.");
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

  const checkoutReturnTo = validJourneyId ? `/checkout?journey=${validJourneyId}` : "/checkout";
  const { clock, expired } = useCountdown(quote ? quote.claims.expires_unix * 1000 : null);
  const pricing = quote?.claims.pricing;
  // The server decides whether this customer may pay; the page only shows its answer.
  const access = quote ? commercialCheckoutAccess(quote) : null;
  const payable = access?.payable === true && quote?.claims.journey_id === selectedJourneyId;

  const handleCreateOrder = async () => {
    if (!customer || !quote || !confirmOrder || !payable || expired || submission.current) return;
    submission.current = true;
    setCreating(true);
    setErrorMsg("");
    try {
      const idempotencyKey = `v2order_${quote.claims.quote_id.replace(/-/g, "")}`;
      const resp = await customerFetch("/api/customer?resource=commerce&action=orders", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          quote: quote.quote,
          idempotency_key: idempotencyKey,
          confirm_order: true,
          confirm_real_transfer: true,
        }),
      }, customer.id);
      if ([409, 503].includes(resp.status)) {
        // The refusal reason comes back with a fresh quotation, so ask for one.
        await fetchQuoteFor(customer, quote.claims.journey_id);
        throw new Error("Đơn chưa được xác nhận. Hãy xem trạng thái mới nhất bên dưới trước khi tiếp tục.");
      }
      if (!resp.ok) {
        throw new Error(
          resp.status === 410
            ? "Báo giá đã hết hạn. Hãy xem mục Đơn hàng trước khi lấy báo giá mới."
            : "Chưa nhận được xác nhận tạo đơn. Hãy xem mục Đơn hàng hoặc bấm lại, đơn sẽ không bị tạo trùng.",
        );
      }
      const order = orderSchema.parse(await resp.json());
      router.push(`/checkout/${order.id}`);
    } catch (err) {
      setErrorMsg(err instanceof TypeError
        ? "Kết nối bị gián đoạn. Hãy xem mục Đơn hàng hoặc bấm lại, đơn sẽ không bị tạo trùng."
        : err instanceof Error ? err.message : "Chưa nhận được thông tin đơn hàng.");
    } finally {
      submission.current = false;
      setCreating(false);
    }
  };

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
            <span>Thanh toán VietQR</span>
          </div>
          <div className="v2j-step-item" data-state="pending">
            <span className="v2j-step-num">4</span>
            <span>Hồ sơ hành trình</span>
          </div>
        </div>

        <div className="mt-8 flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="v2j-eyebrow v2j-eyebrow--sage">Dịch vụ lập kế hoạch ADORA</p>
            <h1 className="v2j-serif mt-2 text-[clamp(2.2rem,4.8vw,3.8rem)] leading-[1.0]">
              {quote && !payable ? "Báo giá dịch vụ." : "Xác nhận & thanh toán."}
            </h1>
          </div>
          <Link href="/account/orders" className="v2j-btn-secondary">Đơn hàng</Link>
        </div>

        {errorMsg ? (
          <div className="v2j-alert v2j-alert--error mt-6" role="alert" data-v2j-checkout-error>
            <p>{errorMsg}</p>
            <button className="v2j-btn-secondary mt-2" type="button" onClick={() => void hydrate()}>Tải lại thông tin</button>
          </div>
        ) : null}

        {loading ? (
          <div className="v2j-dossier-card v2j-dossier-card--ivory mt-8">
            <p className="text-sm text-[var(--v2j-ink-muted)]">Đang tải báo giá. Lần đầu có thể mất đến một phút.</p>
          </div>
        ) : !customer ? (
          <section className="v2j-dossier-card mt-8 max-w-lg" data-v2j-checkout-auth-handoff>
            <p className="v2j-eyebrow v2j-eyebrow--sage">Yêu cầu đăng nhập</p>
            <h2 className="v2j-serif mt-2 text-2xl">Đăng nhập để nhận báo giá</h2>
            <p className="mt-3 text-sm leading-6 text-[var(--v2j-ink-muted)]">
              Đăng nhập hoặc tạo tài khoản, sau đó bạn sẽ được đưa trở lại đúng trang này.
            </p>
            <div className="mt-5 flex flex-wrap gap-3">
              <Link
                href={buildAuthHref("/login", { returnTo: checkoutReturnTo })}
                className="v2j-btn-primary"
                data-v2j-checkout-login-link
              >
                <Lock className="size-4" aria-hidden="true" />
                Đăng nhập & tiếp tục
              </Link>
              <Link
                href={buildAuthHref("/register", { returnTo: checkoutReturnTo })}
                className="v2j-btn-secondary"
              >
                Tạo tài khoản
              </Link>
            </div>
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
                      Bạn chưa lưu hành trình nào. Hãy lưu lịch trình trước khi nhận báo giá.
                    </p>
                    <Link href="/journey" className="v2j-btn-primary mt-4">
                      Mở Không gian hành trình
                    </Link>
                  </div>
                ) : (
                  <div className="mt-3 grid gap-3">
                    <div className="v2j-field min-w-0">
                      <label htmlFor="co-journey-select">Chọn hành trình đã lưu</label>
                      <select
                        id="co-journey-select"
                        className="w-full min-w-0 max-w-full truncate"
                        value={selectedJourneyId ?? ""}
                        disabled={quoting || creating}
                        onChange={(e) => {
                          setSelectedJourneyId(e.target.value);
                          if (e.target.value) void fetchQuoteFor(customer, e.target.value);
                        }}
                      >
                        {savedJourneys.map((sj) => (
                          <option key={sj.id} value={sj.id}>
                            {sj.title} (Phiên bản #{sj.revision} · {formatViDate(sj.updated_at)})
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
                    Đang tạo báo giá…
                  </p>
                </div>
              ) : quote ? (
                <section className="v2j-dossier-card v2j-panel-enter" data-v2j-quote-panel>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="v2j-eyebrow v2j-eyebrow--sage">Báo giá dịch vụ</p>
                    <span className="v2j-pill v2j-pill--pilot">
                      {expired ? "Báo giá đã hết hạn" : `Còn ${clock}`}
                    </span>
                  </div>
                  <h2 className="v2j-serif mt-2 text-3xl">{quote.service.name}</h2>
                  <p className="mt-2 text-sm leading-6 text-[var(--v2j-ink-muted)]">{quote.service.description}</p>

                  <div className="mt-5 grid gap-3 border-y border-[var(--v2j-hairline)] py-4 text-sm">
                    <div className="flex items-center justify-between gap-3">
                      <span>Hành trình đính kèm</span>
                      <strong>
                        {quote.journey_title} (#{quote.claims.journey_revision})
                      </strong>
                    </div>
                    {pricing ? <>
                      <p>{pricing.travelers} người · {pricing.activity_count} điểm tham quan</p>
                      {pricing.lines.filter(line => line.quantity > 0).map(line => (
                        <div key={line.code} className="flex items-start justify-between gap-3">
                          <span>{line.label} × {line.quantity}</span>
                          <strong className="shrink-0">{formatVnd(line.total_vnd)}</strong>
                        </div>
                      ))}
                    </> : null}
                    <div className="flex items-center justify-between gap-3">
                      <span>{payable ? "Phí dịch vụ ADORA phải trả" : "Phí dịch vụ ADORA"}</span>
                      <span
                        className="v2j-serif text-3xl font-bold text-[var(--v2j-forest)]"
                        data-v2j-quote-amount
                      >
                        {formatVnd(quote.claims.charge_amount ?? quote.claims.amount_vnd)}
                      </span>
                    </div>
                  </div>

                  {pricing ? (
                    <section className="mt-5 rounded-lg border border-[var(--v2j-hairline)] p-4 text-sm leading-6" aria-labelledby="co-trip-cost" data-v2j-trip-estimate>
                      <h3 id="co-trip-cost" className="font-semibold">Chi phí chuyến đi, bạn tự trả cho nơi cung cấp</h3>
                      <p className="mt-1">
                        Di chuyển ước tính: {pricing.estimated_travel_subtotal_vnd == null ? "chưa xác định" : `khoảng ${formatVnd(pricing.estimated_travel_subtotal_vnd)}`}. Lưu trú và ăn uống chưa tính.
                        {tickets ? "" : " Vé tham quan chưa tính."}
                      </p>
                      {tickets ? (
                        <div className="mt-3" data-v2j-quote-tickets>
                          <p className="font-semibold">Vé tham quan (trả tại điểm)</p>
                          <TicketCosts tickets={tickets} />
                        </div>
                      ) : null}
                      <p className="mt-1 text-[var(--v2j-ink-muted)]">ADORA không thu hay giữ hộ các khoản này. Chúng không nằm trong phí dịch vụ ở trên.</p>
                    </section>
                  ) : null}

                  <div className="v2j-alert mt-4">
                    <strong>Không bao gồm:</strong> {quote.service.exclusions.replace(/^Không bao gồm:?\s+/iu, "")}
                  </div>

                  {access && !payable ? (
                    <div className="mt-5" data-v2j-payment-access={access.reason}>
                      <p className="v2j-alert" role="status">{access.blockedMessage}</p>
                      {access.orderId ? <Link className="v2j-btn-primary mt-3" href={`/checkout/${access.orderId}`}>Mở đơn hiện có</Link> : null}
                    </div>
                  ) : null}

                  {payable ? <label className="mt-5 flex items-start gap-3 text-sm leading-6">
                    <input
                      type="checkbox"
                      checked={confirmOrder}
                      onChange={(e) => setConfirmOrder(e.target.checked)}
                      data-v2j-checkout-confirm
                      className="mt-1 size-4 accent-[var(--v2j-forest)]"
                    />
                    <span>
                      Tôi đồng ý mua dịch vụ lập kế hoạch và chuyển khoản <strong>{formatVnd(quote.claims.charge_amount ?? quote.claims.amount_vnd)}</strong> bằng tiền thật qua VietQR. Đơn này không tạo đặt chỗ, vé hay hóa đơn thuế. Tôi đã đọc <Link className="underline! underline-offset-4" href="/terms" target="_blank">Điều khoản dịch vụ</Link> và <Link className="underline! underline-offset-4" href="/refund-policy" target="_blank">Chính sách hoàn tiền</Link>.
                    </span>
                  </label> : null}

                  <div className="mt-6 flex flex-wrap gap-3">
                    {payable ? <button
                      type="button"
                      className="v2j-btn-primary"
                      disabled={!confirmOrder || creating || expired}
                      onClick={handleCreateOrder}
                      data-v2j-create-order-btn
                    >
                      <CheckCircle2 className="size-4" aria-hidden="true" />
                      {creating ? "Đang tạo đơn…" : "Tạo đơn & xem mã VietQR"}
                      <ArrowUpRight className="size-4" aria-hidden="true" />
                    </button> : null}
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
            <aside className="v2j-sidebar self-start">
              <div className="v2j-dossier-card v2j-dossier-card--obsidian">
                <p className="v2j-eyebrow">Về báo giá này</p>
                <ul className="mt-4 grid gap-3 text-xs leading-6 text-[#cfc8ba]">
                  <li className="flex gap-2">
                    <ShieldCheck className="mt-0.5 size-4 shrink-0 text-[var(--v2j-gold-bright)]" />
                    <span>Phí do ADORA tính theo hành trình đã lưu và được giữ nguyên trong đơn hàng.</span>
                  </li>
                  <li className="flex gap-2">
                    <FileText className="mt-0.5 size-4 shrink-0 text-[var(--v2j-gold-bright)]" />
                    <span>Sau khi thanh toán được xác nhận, bạn tải được biên nhận và hồ sơ hành trình.</span>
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
