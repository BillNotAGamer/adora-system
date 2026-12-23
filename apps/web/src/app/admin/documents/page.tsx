"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AdminShell, StatusBadge, useAdminContext } from "@/components/admin/admin-shell";
import {
  ADMIN_PAGE_TITLES,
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
  created_at: string;
}

function DocumentsWorkspace() {
  const { staff } = useAdminContext();
  const canDownload = hasPermission(staff, "documents.download");
  const [items, setItems] = useState<DocumentRow[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await adminFetch<{ items: DocumentRow[] }>("documents");
      setItems(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải danh mục hồ sơ PDF.");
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
        <span>Hồ sơ hành trình đã phát hành không thể sửa. Mọi lượt tải được ghi vào nhật ký kiểm toán.</span>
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
                <th>Dung lượng</th>
                <th>Ngày phát hành</th>
                <th>Tải xuống</th>
              </tr>
            </thead>
            <tbody>
              {items.length === 0 ? (
                <tr>
                  <td colSpan={6}>Chưa có hồ sơ hành trình nào được phát hành.</td>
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
                      {d.pdf_available ? `${(d.pdf_size_bytes / 1024).toFixed(1)} KB` : "—"}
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
                          Tải PDF
                        </a>
                      ) : (
                        <span className="ops-kpi-meta">
                          {d.pdf_available ? "Không có quyền tải" : "Chưa sẵn sàng"}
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
      title={ADMIN_PAGE_TITLES["/admin/documents"]}
      subtitle="Đối chiếu mã SHA-256 của hồ sơ đã giao cho khách hàng. Không sửa đè và không có liên kết công khai."
      requiredPermissions={["documents.read"]}
    >
      <DocumentsWorkspace />
    </AdminShell>
  );
}
