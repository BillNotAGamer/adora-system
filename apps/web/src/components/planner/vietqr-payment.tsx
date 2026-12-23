"use client";

import Image from "next/image";
import Link from "next/link";
import { useEffect, useState } from "react";
import { customerFetch } from "@/lib/customer-session";
import { bankDisplayName, formatDemoVnd, paymentSchema } from "@/lib/commerce-contract";
import { nextPollDelay, transferSummary, type Payment } from "@/lib/payment-view";
import { travelTimestamp } from "@/lib/travel-presentation";

export function useCountdown(expiresAt?: string | number | null) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!expiresAt) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [expiresAt]);
  const deadline = typeof expiresAt === "number" ? expiresAt : Date.parse(expiresAt ?? "");
  const seconds = Math.max(0, Math.ceil((deadline - now) / 1000));
  return {
    expired: seconds === 0,
    clock: Number.isFinite(seconds)
      ? `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`
      : "",
  };
}

const messages = {
  pending: "Đang chờ nhận chuyển khoản",
  expired: "Mã đã hết hạn",
  manual_review: "ADORA đang đối soát",
  paid: "Đã nhận chuyển khoản",
  cancelled: "Đơn đã hủy",
  refunded: "Đã hoàn tiền",
  closed: "Khoản chuyển đã được đóng",
};

export function VietqrPayment({ orderId, owner, onExpired }: {
  orderId: string;
  owner: string;
  onExpired: () => void;
}) {
  const [payment, setPayment] = useState<Payment | null>(null);
  const [notice, setNotice] = useState("");
  const [qrFailed, setQrFailed] = useState(false);
  const [generation, setGeneration] = useState(0);
  const { expired, clock } = useCountdown(payment?.expires_at);
  const api = (action: string) => `/api/customer?resource=commerce&action=${action}&id=${orderId}`;
  const headers = { "X-Adora-Expected-Customer": owner };

  useEffect(() => {
    const controller = new AbortController();
    const url = (action: string) => `/api/customer?resource=commerce&action=${action}&id=${orderId}`;
    const options = {
      headers: { "X-Adora-Expected-Customer": owner },
      signal: controller.signal,
      cache: "no-store" as const,
    };
    let timer: number | undefined;
    let latest: Payment | null = null;
    let failures = 0;
    let reading = false;
    function update(raw: unknown) {
      if (controller.signal.aborted) return;
      latest = paymentSchema.parse(raw);
      setPayment(latest);
      setNotice("");
      failures = 0;
    }
    function schedule() {
      window.clearTimeout(timer);
      if (controller.signal.aborted) return;
      const delay = nextPollDelay(latest, failures, Date.now());
      // A hidden tab waits; `resume` reads the state again as soon as the customer returns.
      if (delay !== null && !document.hidden) timer = window.setTimeout(() => void poll(), delay);
    }
    async function poll() {
      if (controller.signal.aborted || reading) return;
      reading = true;
      try {
        const response = await customerFetch(url("payment"), {
          ...options, signal: AbortSignal.any([options.signal, AbortSignal.timeout(20000)]),
        }, owner);
        if (response.status === 401) return onExpired();
        if (!response.ok) throw new Error();
        update(await response.json());
      } catch {
        failures++;
        if (!controller.signal.aborted) setNotice("Kết nối bị gián đoạn, ADORA đang thử lại. Nếu đã chuyển tiền, hãy giữ biên lai và không chuyển thêm.");
      } finally {
        reading = false;
      }
      schedule();
    }
    async function stream() {
      reading = true;
      try {
        const response = await customerFetch(url("payment-events"), {
          ...options, signal: AbortSignal.any([options.signal, AbortSignal.timeout(27000)]),
        }, owner);
        if (response.status === 401) return onExpired();
        if (!response.ok || !response.body) throw new Error();
        const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
        try {
          let buffer = "";
          while (true) {
            const chunk = await reader.read();
            if (chunk.done) break;
            buffer += chunk.value;
            if (buffer.length > 65536) throw new Error();
            const events = buffer.split("\n\n");
            buffer = events.pop() ?? "";
            for (const event of events) {
              if (event.startsWith("data: ")) update(JSON.parse(event.slice(6)));
            }
          }
        } finally {
          await reader.cancel().catch(() => undefined);
        }
      } catch {
        // Polling reads the same durable order state when the stream disconnects.
      } finally {
        reading = false;
      }
      if (latest) schedule();
      else await poll();
    }
    function resume() {
      if (document.hidden || (latest && nextPollDelay(latest, 0, Date.now()) === null && latest.status !== "expired")) return;
      window.clearTimeout(timer);
      void poll();
    }
    void stream();
    document.addEventListener("visibilitychange", resume);
    window.addEventListener("focus", resume);
    window.addEventListener("online", resume);
    window.addEventListener("pageshow", resume);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", resume);
      window.removeEventListener("focus", resume);
      window.removeEventListener("online", resume);
      window.removeEventListener("pageshow", resume);
    };
  }, [orderId, owner, onExpired, generation]);

  async function download(action: "payment-receipt" | "travel-pack") {
    try {
      const response = await customerFetch(api(action), { headers }, owner);
      if (response.status === 401) return onExpired();
      if (!response.ok) throw new Error();
      const objectUrl = URL.createObjectURL(await response.blob());
      const anchor = document.createElement("a");
      anchor.href = objectUrl;
      anchor.download = `adora-${action}-${orderId.slice(0, 8)}.pdf`;
      anchor.click();
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
    } catch {
      setNotice("Chưa tải được tài liệu. Bạn có thể tải lại trong “Tài liệu & biên nhận”.");
    }
  }

  const state = payment?.status === "pending" && expired ? "expired" : payment?.status;
  const description = payment?.transfer_description;
  const money = payment ? transferSummary(payment) : null;
  const documents = state === "paid" || (state === "refunded" && Boolean(payment?.received_amount));

  async function copyField(value: string) {
    try {
      await navigator.clipboard.writeText(value);
      setNotice("Đã sao chép.");
    } catch {
      setNotice("Chưa sao chép được. Hãy chọn và sao chép trực tiếp trên trang.");
    }
  }

  return (
    <section className="v2j-dossier-card mt-8" data-vietqr-payment>
      <p className="v2j-eyebrow v2j-eyebrow--sage">Thanh toán VietQR</p>
      <h1 className="v2j-serif mt-2 text-3xl" aria-live="polite">
        {state ? messages[state] : "Đang tải trạng thái thanh toán"}
      </h1>
      {payment ? <p className="mt-3">Phí dịch vụ ADORA: <strong>{formatDemoVnd(payment.charge_amount)}</strong>, chuyển khoản bằng tiền thật. Đơn không gồm đặt phòng, vé máy bay hay hóa đơn thuế.</p> : null}
      <p className="mt-2 flex flex-wrap items-center gap-2">
        <span>Mã đơn <code className="break-all">{orderId}</code></span>
        <button type="button" className="v2j-btn-secondary v2j-btn-sm" onClick={() => void copyField(orderId)}>Sao chép mã đơn</button>
      </p>
      {payment?.payment_reference ? <p className="mt-2">Mã đối chiếu <code>{payment.payment_reference}</code></p> : null}
      {money ? <p className="mt-3" data-vietqr-transferred>{money}</p> : null}
      {payment && state === "pending" && payment.account_number && description ? (
        <div className="mt-5 grid gap-6 sm:grid-cols-[14rem_minmax(0,1fr)]">
          {payment.qr_url && !qrFailed
            ? <Image unoptimized src={payment.qr_url} alt="Mã VietQR thanh toán phí dịch vụ ADORA" width={224} height={224} referrerPolicy="no-referrer" className="rounded-lg bg-white" onError={() => setQrFailed(true)} />
            : <p className="text-sm">Chưa hiển thị được mã VietQR. Hãy nhập thông tin chuyển khoản theo hướng dẫn trên trang.</p>}
          <div className="min-w-0">
            <p>Thời gian còn lại <strong>{clock}</strong></p>
            <dl className="mt-3 grid gap-2 break-words">
              <div><dt>Ngân hàng</dt><dd>{bankDisplayName(payment.bank)}</dd></div>
              <div><dt>Chủ tài khoản</dt><dd>{payment.account_name}</dd></div>
              <div><dt>Số tài khoản</dt><dd><code>{payment.account_number}</code></dd></div>
              <div>
                <dt>Nội dung chuyển khoản</dt>
                <dd><code>{description}</code></dd>
              </div>
            </dl>
            <div className="mt-3 flex flex-wrap gap-2">
              <button type="button" className="v2j-btn-secondary v2j-btn-sm" onClick={() => void copyField(payment.account_number ?? "")}>Sao chép số tài khoản</button>
              <button type="button" className="v2j-btn-secondary v2j-btn-sm" onClick={() => void copyField(String(payment.charge_amount))}>Sao chép số tiền</button>
              <button type="button" className="v2j-btn-secondary v2j-btn-sm" onClick={() => void copyField(description)}>Sao chép nội dung</button>
            </div>
            <p className="mt-3 text-sm">Giữ nguyên số tiền và nội dung chuyển khoản. Nếu đã chuyển, hãy chờ xác nhận tại đây, không chuyển thêm lần nữa.</p>
          </div>
        </div>
      ) : null}
      {state === "pending" && (!payment?.account_number || !description) ? <p className="mt-3">Hướng dẫn chuyển khoản đang tạm dừng. Đừng chuyển tiền cho đơn này.</p> : null}
      {state === "expired" && payment ? <p className="mt-3">Đừng chuyển khoản cho đơn này nữa, hạn chuyển là {travelTimestamp(payment.expires_at)}. Nếu đã chuyển, hãy giữ biên lai và chờ kết quả đối soát tại đây, đừng tạo đơn mới.</p> : null}
      {state === "manual_review" ? <p className="mt-3">Hãy giữ biên lai ngân hàng và mã đơn. Vui lòng chờ kết quả, không chuyển thêm.</p> : null}
      {state === "closed" ? <p className="mt-3">ADORA đã kiểm tra xong và không ghi nhận khoản chuyển này là thanh toán. Nếu bạn thấy chưa đúng, hãy xem trang <Link className="underline underline-offset-4" href="/support">Hỗ trợ</Link>.</p> : null}
      {payment?.can_start_new_order ? (
        <div className="v2j-alert mt-4" data-vietqr-new-order>
          <p>Nếu bạn chưa chuyển tiền cho đơn này, bạn có thể lấy báo giá và mã VietQR mới. Đơn cũ vẫn được giữ để tra cứu.</p>
          <Link className="v2j-btn-primary mt-3" href={`/checkout?journey=${payment.journey_id}`}>Lấy báo giá mới</Link>
        </div>
      ) : null}
      {documents && payment ? (
        <div className="mt-4">
          <p>ADORA đã ghi nhận {formatDemoVnd(payment.received_amount)}.</p>
          <div className="mt-4 flex flex-wrap gap-3">
            <Link className="v2j-btn-gold" href={`/checkout/${orderId}/complete`}>Mở hồ sơ hành trình →</Link>
            <button className="v2j-btn-primary" onClick={() => void download("payment-receipt")}>Tải biên nhận</button>
            <button className="v2j-btn-secondary" onClick={() => void download("travel-pack")}>Tải hồ sơ (PDF)</button>
            <Link className="v2j-btn-secondary" href="/account/documents">Tài liệu & biên nhận</Link>
          </div>
        </div>
      ) : null}
      {notice ? <p className="v2j-alert mt-4" role="status">{notice}</p> : null}
      <div className="mt-5 flex flex-wrap gap-3">
        {state !== "paid" && state !== "cancelled" && state !== "refunded" ? <button type="button" className="v2j-btn-secondary" onClick={() => setGeneration(value => value + 1)}>Kiểm tra trạng thái</button> : null}
        <Link className="v2j-btn-secondary" href="/account/orders">Đơn hàng</Link>
        <Link className="v2j-btn-secondary" href="/support">Hỗ trợ</Link>
      </div>
    </section>
  );
}
