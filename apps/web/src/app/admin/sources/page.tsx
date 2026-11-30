"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AdminShell, StatusBadge } from "@/components/admin/admin-shell";
import { adminFetch, formatAdminDate } from "@/lib/admin-client";

interface SourceRow {
  id: string;
  source_key: string;
  source_name: string;
  snapshot_version: string;
  license_code: string;
  attribution_text: string;
  verification_status: string;
  allow_internal_processing: boolean;
  allow_customer_presentation: boolean;
  allow_public_redistribution: boolean;
  allow_external_ai_transmission: boolean;
  review_notes: string | null;
  reviewed_at: string | null;
}

function SourcesWorkspace() {
  const [items, setItems] = useState<SourceRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await adminFetch<{ items: SourceRow[] }>("sources");
      setItems(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải danh mục nguồn dữ liệu.");
    }
  }, []);

  useEffect(() => {
    const t = window.setTimeout(() => {
      void load();
    }, 0);
    return () => window.clearTimeout(t);
  }, [load]);

  const toggleCustomerPresentation = async (row: SourceRow) => {
    setError(null);
    setNotice(null);
    try {
      await adminFetch(`sources/${row.id}`, {
        method: "PATCH",
        body: {
          allow_customer_presentation: !row.allow_customer_presentation,
          review_notes: "Cập nhật quyền hiển thị biên tập từ Operations Studio",
        },
      });
      setNotice(`Đã cập nhật trạng thái hiển thị cho nguồn ${row.source_name}.`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể cập nhật quyền nguồn dữ liệu.");
    }
  };

  return (
    <>
      <div className="ops-banner" data-tone="info">
        <span>
          <strong>Chính sách bảo vệ nguồn:</strong> Quyền truyền dữ liệu thô ra AI bên ngoài (External AI Transmission)
          và tái phân phối công khai (Public Redistribution) luôn bị khoá cứng ở mức hệ thống.
        </span>
      </div>

      {error && (
        <div className="ops-banner" data-tone="danger" role="alert">
          <span>{error}</span>
        </div>
      )}
      {notice && (
        <div className="ops-banner" data-tone="success">
          <span>{notice}</span>
        </div>
      )}

      <div className="ops-card">
        <div className="ops-table-wrap">
          <table className="ops-table">
            <thead>
              <tr>
                <th>Nguồn dữ liệu &amp; Giấy phép</th>
                <th>Xác minh</th>
                <th>Xử lý nội bộ</th>
                <th>Hiển thị khách hàng</th>
                <th>Tái phân phối công khai</th>
                <th>Gửi AI ngoài</th>
                <th>Thao tác</th>
              </tr>
            </thead>
            <tbody>
              {items.map((s) => (
                <tr key={s.id}>
                  <td>
                    <div style={{ fontWeight: 600 }}>{s.source_name}</div>
                    <div className="ops-mono" style={{ color: "#6f7c77" }}>
                      {s.source_key} · {s.license_code} · {s.snapshot_version}
                    </div>
                    <div className="ops-kpi-meta">{s.attribution_text}</div>
                    {s.reviewed_at && (
                      <div className="ops-kpi-meta">Rà soát: {formatAdminDate(s.reviewed_at)}</div>
                    )}
                  </td>
                  <td>
                    <StatusBadge status={s.verification_status} />
                  </td>
                  <td>
                    <StatusBadge status={s.allow_internal_processing ? "active" : "archived"} label={s.allow_internal_processing ? "Cho phép" : "Tắt"} />
                  </td>
                  <td>
                    <StatusBadge status={s.allow_customer_presentation ? "active" : "warn"} label={s.allow_customer_presentation ? "Cho phép" : "Chặn"} />
                  </td>
                  <td>
                    <StatusBadge status="restricted" label="Khoá cứng" />
                  </td>
                  <td>
                    <StatusBadge status="restricted" label="Khoá cứng" />
                  </td>
                  <td>
                    <button
                      type="button"
                      className="ops-btn ops-btn-secondary ops-btn-sm"
                      onClick={() => void toggleCustomerPresentation(s)}
                    >
                      {s.allow_customer_presentation ? "Tắt hiển thị" : "Bật hiển thị"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}

export default function AdminSourcesPage() {
  return (
    <AdminShell
      title="Nguồn dữ liệu & Quyền sử dụng"
      subtitle="Quản trị 4 cờ quyền độc lập cho các tập dữ liệu nền của ADORA và bảo đảm không bao giờ lộ dữ liệu thô ra AI bên ngoài."
      requiredPermissions={["sources.manage"]}
    >
      <SourcesWorkspace />
    </AdminShell>
  );
}
