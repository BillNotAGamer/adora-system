"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AdminShell, StatusBadge, useAdminContext } from "@/components/admin/admin-shell";
import {
  adminFetch,
  adminTravelPackDownloadUrl,
  formatAdminDate,
  hasPermission,
} from "@/lib/admin-client";

interface DocumentRow {
  order_id: string;
  journey_id: string;
  journey_revision: number;
  customer_email: string | null;
  order_status: string | null;
  snapshot_sha256: string;
  pdf_sha256: string | null;
  pdf_available: boolean;
  pdf_size_bytes: number;
  renderer_version: string | null;
  created_at: string;
}

function DocumentsWorkspace() {
  const { staff } = useAdminContext();
  const canDownload = hasPermission(staff, "documents.download");
  const [items, setItems] = useState<DocumentRow[]>([]);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await adminFetch<{ immutability_notice: string; items: DocumentRow[] }>("documents");
      setNotice(res.immutability_notice);
      setItems(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải danh mục hồ sơ Travel Dossier.");
    }
  }, []);

  useEffect(() => {
    const t = window.setTimeout(() => {
      void load();
    }, 0);
    return () => window.clearTimeout(t);
  }, [load]);

  return (
    <>
      <div className="ops-banner" data-tone="info">
        <span>
          {notice ||
            "Hồ sơ Travel Dossier PDF sau khi phát hành là bất biến (immutable bytes) và mọi lượt tải đều được kiểm toán."}
        </span>
      </div>
      {error && (
        <div className="ops-banner" data-tone="danger">
          <span>{error}</span>
        </div>
      )}

      <div className="ops-card">
        <div className="ops-table-wrap">
          <table className="ops-table">
            <thead>
              <tr>
                <th>Đơn hàng &amp; Khách hàng</th>
                <th>Trạng thái</th>
                <th>SHA-256 PDF</th>
                <th>Dung lượng / Renderer</th>
                <th>Ngày phát hành</th>
                <th>Tải xuống kiểm toán</th>
              </tr>
            </thead>
            <tbody>
              {items.length === 0 ? (
                <tr>
                  <td colSpan={6}>Chưa có hồ sơ Travel Dossier nào được phát hành.</td>
                </tr>
              ) : (
                items.map((d) => (
                  <tr key={d.order_id}>
                    <td>
                      <div className="ops-mono">{d.order_id.slice(0, 12)}…</div>
                      <div className="ops-kpi-meta">{d.customer_email || "—"}</div>
                    </td>
                    <td>
                      <StatusBadge status={d.order_status || "neutral"} />
                    </td>
                    <td className="ops-mono">
                      {d.pdf_sha256 ? `${d.pdf_sha256.slice(0, 18)}…` : "Chưa xuất PDF"}
                    </td>
                    <td>
                      {d.pdf_available ? `${(d.pdf_size_bytes / 1024).toFixed(1)} KB` : "—"} ·{" "}
                      {d.renderer_version || "—"}
                    </td>
                    <td>{formatAdminDate(d.created_at)}</td>
                    <td>
                      {d.pdf_available && canDownload ? (
                        <a
                          href={adminTravelPackDownloadUrl(d.order_id)}
                          target="_blank"
                          rel="noreferrer"
                          className="ops-btn ops-btn-primary ops-btn-sm"
                        >
                          Tải PDF (Có kiểm toán)
                        </a>
                      ) : (
                        <span className="ops-kpi-meta">
                          {d.pdf_available ? "Thiếu quyền documents.download" : "Chưa sẵn sàng"}
                        </span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}

export default function AdminDocumentsPage() {
  return (
    <AdminShell
      title="Hồ sơ Travel Dossier (Bất biến)"
      subtitle="Kiểm tra toàn vẹn SHA-256 của tệp PDF đã giao cho khách hàng. Không hỗ trợ sửa đè hoặc chia sẻ URL công khai."
      requiredPermissions={["documents.read"]}
    >
      <DocumentsWorkspace />
    </AdminShell>
  );
}
