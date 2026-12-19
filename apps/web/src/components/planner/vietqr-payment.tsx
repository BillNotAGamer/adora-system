"use client";

import Image from "next/image";
import Link from "next/link";
import { useEffect, useState } from "react";
import { formatDemoVnd, paymentSchema } from "@/lib/commerce-contract";
import { travelTimestamp } from "@/lib/travel-presentation";
import type { ApiComponents } from "@adora/api-client";

type Payment = ApiComponents["schemas"]["PaymentView"];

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
    let terminal = false;
    let failures = 0;
    let polls = 0;
    function update(raw: unknown) {
      if (controller.signal.aborted) return;
      const confirmed = paymentSchema.parse(raw);
      setPayment(confirmed);
      setNotice("");
      failures = 0;
      terminal = confirmed.status === "paid" || confirmed.status === "cancelled";
    }
    async function poll() {
      if (controller.signal.aborted || terminal) return;
      try {
        const response = await fetch(url("payment"), {
          ...options, signal: AbortSignal.any([options.signal, AbortSignal.timeout(20000)]),
        });
        if (response.status === 401) return onExpired();
        if (!response.ok) throw new Error();
        update(await response.json());
      } catch {
        failures++;
        if (!controller.signal.aborted) setNotice("Kết nối gián đoạn. Nếu đã chuyển tiền, hãy giữ chứng từ và chờ đối soát.");
      }
      polls++;
      if (!controller.signal.aborted && !terminal && polls < 36 && failures < 5) {
        timer = window.setTimeout(poll, Math.min(30000, 5000 * 2 ** failures));
      } else if (!controller.signal.aborted && !terminal) {
        setNotice("Đã tạm dừng tự làm mới. Bạn có thể kiểm tra lại trạng thái hoặc quay lại đơn sau.");
      }
    }
    async function stream() {
      try {
        const response = await fetch(url("payment-events"), {
          ...options, signal: AbortSignal.any([options.signal, AbortSignal.timeout(27000)]),
        });
        if (response.status === 401) return onExpired();
        if (!response.ok || !response.body) throw new Error();
        const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
        try {
          let buffer = "";
          while (!terminal) {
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
      }
      await poll();
    }
    void stream();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [orderId, owner, onExpired, generation]);

  async function download(action: "payment-receipt" | "travel-pack") {
    try {
      const response = await fetch(api(action), { headers, cache: "no-store" });
      if (response.status === 401) return onExpired();
      if (!response.ok) throw new Error();
      const objectUrl = URL.createObjectURL(await response.blob());
      const anchor = document.createElement("a");
      anchor.href = objectUrl;
      anchor.download = `adora-${action}-${orderId.slice(0, 8)}.pdf`;
      anchor.click();
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
    } catch {
      setNotice("Tài liệu chưa tải được. Bạn có thể thử lại trong mục Tài liệu.");
    }
  }

  const state = payment?.status === "pending" && expired ? "expired" : payment?.status;
  const description = payment?.transfer_description;

  async function copyField(value: string) {
    try {
      await navigator.clipboard.writeText(value);
      setNotice("Đã sao chép.");
    } catch {
      setNotice("Bạn có thể chọn và sao chép thông tin hiển thị trên đơn.");
    }
  }

  return (
    <section className="v2j-dossier-card mt-8" data-vietqr-payment>
      <p className="v2j-eyebrow v2j-eyebrow--sage">Thanh toán VietQR</p>
      <h1 className="v2j-serif mt-2 text-3xl" aria-live="polite">
        {state ? messages[state] : "Đang tải trạng thái thanh toán"}
      </h1>
      {payment ? <p className="mt-3">Phí dịch vụ phải chuyển <strong>{formatDemoVnd(payment.charge_amount)}</strong>.</p> : null}
      {payment?.payment_reference ? <p className="mt-2">Mã đối chiếu <code>{payment.payment_reference}</code></p> : null}
      {payment && state === "pending" && payment.account_number && description ? (
        <div className="mt-5 grid gap-6 sm:grid-cols-[14rem_minmax(0,1fr)]">
          {payment.qr_url && !qrFailed
            ? <Image unoptimized src={payment.qr_url} alt="Mã VietQR thanh toán phí dịch vụ ADORA" width={224} height={224} referrerPolicy="no-referrer" className="rounded-lg bg-white" onError={() => setQrFailed(true)} />
            : <p className="text-sm">Mã VietQR chưa hiển thị. Bạn có thể nhập thông tin chuyển khoản ở bên cạnh.</p>}
          <div className="min-w-0">
            <p>Thời gian còn lại <strong>{clock}</strong></p>
            <dl className="mt-3 grid gap-2 break-words">
              <div><dt>Ngân hàng</dt><dd>{payment.bank}</dd></div>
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
            <p className="mt-3 text-sm">Giữ nguyên số tiền và nội dung. Nếu đã chuyển, hãy chờ xác nhận trên đơn trước khi thực hiện thêm giao dịch.</p>
          </div>
        </div>
      ) : null}
      {state === "pending" && (!payment?.account_number || !description) ? <p className="mt-3">Hướng dẫn chuyển khoản đang tạm dừng.</p> : null}
      {state === "expired" && payment ? <p className="mt-3">Dừng chuyển khoản. Hạn chuyển khoản là {travelTimestamp(payment.expires_at)}. Nếu đã chuyển, hãy giữ chứng từ và theo dõi đối soát trên đơn này.</p> : null}
      {state === "manual_review" ? <p className="mt-3">Giữ chứng từ ngân hàng và mã đơn. Vui lòng chờ xử lý trước khi chuyển thêm.</p> : null}
      {state === "paid" && payment ? (
        <div className="mt-4">
          <p>ADORA đã ghi nhận {formatDemoVnd(payment.received_amount)}.</p>
          <div className="mt-4 flex flex-wrap gap-3">
            <button className="v2j-btn-primary" onClick={() => void download("payment-receipt")}>Tải biên nhận</button>
            <button className="v2j-btn-secondary" onClick={() => void download("travel-pack")}>Tải hồ sơ hành trình</button>
          </div>
        </div>
      ) : null}
      {notice ? <p className="v2j-alert mt-4" role="status">{notice}</p> : null}
      <div className="mt-5 flex flex-wrap gap-3">
        {state !== "paid" && state !== "cancelled" ? <button type="button" className="v2j-btn-secondary" onClick={() => setGeneration(value => value + 1)}>Kiểm tra trạng thái</button> : null}
        <Link className="v2j-btn-secondary" href="/account/orders">Lịch sử đơn</Link>
      </div>
    </section>
  );
}
