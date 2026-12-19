"use client";

import { Download, FileCheck2, FileText, ShieldCheck } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { AccountShell } from "@/components/account/account-shell";
import {
  formatViDateTime,
  formatVndAmount,
  type AccountDocumentDto,
  type AccountDocumentsPageDto,
  type CustomerSessionUser,
} from "@/lib/account-client";

const PAGE_SIZE = 12;

function DocumentsContent({ customer }: Readonly<{ customer: CustomerSessionUser }>) {
  const [page, setPage] = useState<AccountDocumentsPageDto | null>(null);
  const [docType, setDocType] = useState<"all" | AccountDocumentDto["document_type"]>("all");
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [downloadingKey, setDownloadingKey] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");

  const fetchDocs = useCallback(async () => {
    setLoading(true);
    setErrorMsg("");
    try {
      const qs = new URLSearchParams({
        section: "documents",
        type: docType,
        limit: String(PAGE_SIZE),
        offset: String(offset),
      });
      const resp = await fetch(`/api/customer/account?${qs.toString()}`, {
        cache: "no-store",
        headers: { "X-Adora-Expected-Customer": customer.id },
      });
      if (!resp.ok) throw new Error("Không thể tải tài liệu.");
      setPage((await resp.json()) as AccountDocumentsPageDto);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Đã có lỗi xảy ra.");
    } finally {
      setLoading(false);
    }
  }, [customer.id, docType, offset]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void fetchDocs();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [fetchDocs]);

  const handleDownload = async (doc: AccountDocumentDto) => {
    const key = `${doc.document_type}-${doc.order_id}-${doc.attempt_id ?? "pack"}`;
    setDownloadingKey(key);
    setStatusMsg("");
    setErrorMsg("");
    try {
      const action = doc.document_type === "travel_dossier" ? "travel-pack"
        : doc.document_type === "sepay_receipt" ? "payment-receipt" : "receipt";
      const targetId = doc.document_type === "demo_receipt" ? doc.attempt_id : doc.order_id;
      if (!targetId) throw new Error("Thiếu mã tài liệu hợp lệ.");
      const resp = await fetch(`/api/customer?resource=commerce&action=${action}&id=${targetId}`, {
        cache: "no-store",
        headers: { "X-Adora-Expected-Customer": customer.id },
      });
      if (!resp.ok) throw new Error("Không thể tải PDF. Vui lòng đăng nhập lại rồi thử.");
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download =
        doc.document_type === "travel_dossier"
          // Only a simulated order's dossier carries a payment attempt.
          ? `ADORA-Travel-Dossier-${doc.attempt_id ? "DEMO-" : ""}${doc.order_id.slice(0, 8)}.pdf`
          : `ADORA-Receipt-${doc.document_type === "sepay_receipt" ? "VietQR" : "DEMO"}-${targetId.slice(0, 8)}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 10000);
      setStatusMsg("Đã tải PDF.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Tải tài liệu thất bại.");
    } finally {
      setDownloadingKey(null);
    }
  };

  return (
    <div className="grid gap-5" data-v2a-documents-page>
      <div className="v2a-banner v2a-banner--info flex items-start gap-2.5">
        <ShieldCheck className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
        <span>
          Biên nhận VietQR ghi số tiền ADORA thực nhận; biên nhận mô phỏng không thu tiền thật. Tài liệu ở đây không phải hóa đơn thuế, vé hay xác nhận đặt chỗ.
        </span>
      </div>

      <div className="flex flex-wrap gap-2" role="group" aria-label="Lọc loại tài liệu">
        {[
          { id: "all" as const, label: "Tất cả" },
          { id: "travel_dossier" as const, label: "Hồ sơ hành trình" },
          { id: "demo_receipt" as const, label: "Biên nhận mô phỏng" },
          { id: "sepay_receipt" as const, label: "Biên nhận VietQR" },
        ].map((item) => (
          <button
            key={item.id}
            type="button"
            className="v2a-chip-btn"
            data-active={docType === item.id}
            onClick={() => {
              setDocType(item.id);
              setOffset(0);
            }}
          >
            {item.label}
          </button>
        ))}
      </div>

      {statusMsg ? (
        <div className="v2a-banner v2a-banner--success" role="status" data-v2a-doc-status>
          {statusMsg}
        </div>
      ) : null}
      {errorMsg ? (
        <div className="v2a-banner v2a-banner--error" role="alert">
          {errorMsg}
        </div>
      ) : null}

      {loading ? (
        <section className="v2a-surface" aria-busy="true">
          <p className="text-sm text-[var(--v2a-ink-muted)]">Đang tải tài liệu…</p>
        </section>
      ) : !page || page.items.length === 0 ? (
        <section className="v2a-surface v2a-surface--white py-10 text-center" data-v2a-docs-empty>
          <FileText className="mx-auto size-8 text-[var(--v2a-gold)]" aria-hidden="true" />
          <h2 className="v2a-serif mt-3 text-2xl">Chưa có tài liệu nào</h2>
          <p className="mx-auto mt-2 max-w-md text-sm text-[var(--v2a-ink-muted)]">
            Hoàn tất đơn hàng cho một hành trình đã lưu để nhận hồ sơ PDF.
          </p>
        </section>
      ) : (
        <div className="grid gap-3.5">
          {page.items.map((doc) => {
            const key = `${doc.document_type}-${doc.order_id}-${doc.attempt_id ?? "pack"}`;
            const isDossier = doc.document_type === "travel_dossier";
            return (
              <article
                key={key}
                className="v2a-surface v2a-surface--white flex flex-wrap items-center justify-between gap-4"
                data-v2a-doc-card={doc.document_type}
              >
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className={`v2a-pill ${isDossier ? "v2a-pill--obsidian" : "v2a-pill--verified"}`}>
                      <FileCheck2 className="size-3.5" aria-hidden="true" />
                      {isDossier ? "Hồ sơ hành trình (PDF)" : doc.document_type === "sepay_receipt" ? "Biên nhận VietQR" : "Biên nhận mô phỏng"}
                    </span>
                    {doc.sha256_prefix ? (
                      <span className="text-[0.7rem] text-[var(--v2a-ink-muted)]">
                        Mã kiểm tra tệp: <code>{doc.sha256_prefix}…</code>
                      </span>
                    ) : null}
                  </div>
                  <h2 className="v2a-serif mt-2 text-xl text-[var(--v2a-ink)]">
                    {doc.journey_title}
                  </h2>
                  <p className="mt-1 text-xs text-[var(--v2a-ink-muted)]">
                    {doc.destination_label} · {formatVndAmount(doc.amount_vnd)} · Phát hành{" "}
                    {formatViDateTime(doc.issued_at)}
                  </p>
                  <p className="mt-1 text-xs text-[var(--v2a-ink-muted)]">{doc.disclaimer}</p>
                </div>

                <button
                  type="button"
                  disabled={downloadingKey === key}
                  onClick={() => void handleDownload(doc)}
                  className="v2a-btn-primary v2a-btn-sm shrink-0"
                  data-v2a-doc-download={doc.document_type}
                >
                  <Download className="size-3.5" aria-hidden="true" />
                  {downloadingKey === key ? "Đang tải…" : "Tải PDF"}
                </button>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}

export default function AccountDocumentsPage() {
  return (
    <AccountShell
      section="documents"
      title="Tài liệu & biên nhận"
      subtitle="Tải lại hồ sơ hành trình và biên nhận đã phát hành. Chỉ bạn tải được."
    >
      {(customer) => <DocumentsContent customer={customer} />}
    </AccountShell>
  );
}
