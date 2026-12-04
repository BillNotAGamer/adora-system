"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AdminShell } from "@/components/admin/admin-shell";
import { adminFetch, formatAdminDate } from "@/lib/admin-client";

interface AuditRow {
  id: string;
  actor_email: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

export default function AdminAuditPage() {
  const [items, setItems] = useState<AuditRow[]>([]);
  const [notice, setNotice] = useState("");
  const [actionFilter, setActionFilter] = useState("");
  const [entityFilter, setEntityFilter] = useState("");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const res = await adminFetch<{ immutability_notice: string; items: AuditRow[] }>("audit", {
        query: {
          action: actionFilter.trim() || undefined,
          entity_type: entityFilter.trim() || undefined,
          limit: 120,
        },
      });
      setNotice(res.immutability_notice);
      setItems(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải nhật ký kiểm toán.");
    }
  }, [actionFilter, entityFilter]);

  useEffect(() => {
    const t = window.setTimeout(() => {
      void load();
    }, 0);
    return () => window.clearTimeout(t);
  }, [load]);

  return (
    <AdminShell
      title="Nhật ký kiểm toán (Append-Only)"
      subtitle="Tra cứu toàn bộ sự kiện nhạy cảm với dữ liệu mật khẩu/token đã tự động che mờ (redacted). Không thể chỉnh sửa hay xoá."
      requiredPermissions={["audit.read"]}
    >
      <div className="ops-banner" data-tone="info">
        <span>{notice || "Nhật ký kiểm toán là chỉ-đọc và tự động loại bỏ thông tin nhạy cảm."}</span>
      </div>
      {error && (
        <div className="ops-banner" data-tone="danger">
          <span>{error}</span>
        </div>
      )}

      <div className="ops-card">
        <div className="ops-card-header">
          <div className="ops-actions-row" style={{ flex: 1 }}>
            <input
              type="search"
              className="ops-input"
              style={{ maxWidth: 260 }}
              placeholder="Lọc hành động (vd: cms., admin.customer.)…"
              value={actionFilter}
              onChange={(e) => setActionFilter(e.target.value)}
            />
            <input
              type="search"
              className="ops-input"
              style={{ maxWidth: 220 }}
              placeholder="Loại đối tượng (vd: service_order)…"
              value={entityFilter}
              onChange={(e) => setEntityFilter(e.target.value)}
            />
            <button type="button" className="ops-btn ops-btn-secondary" onClick={() => void load()}>
              Áp dụng bộ lọc
            </button>
          </div>
          <span className="ops-kpi-meta">{items.length} bản ghi gần nhất</span>
        </div>

        <div className="ops-table-wrap">
          <table className="ops-table">
            <thead>
              <tr>
                <th>Thời điểm</th>
                <th>Nhân sự thực hiện</th>
                <th>Hành động</th>
                <th>Đối tượng</th>
                <th>Dữ liệu chi tiết (Đã che mờ)</th>
              </tr>
            </thead>
            <tbody>
              {items.length === 0 ? (
                <tr>
                  <td colSpan={5}>Chưa có bản ghi kiểm toán khớp bộ lọc.</td>
                </tr>
              ) : (
                items.map((row) => (
                  <tr key={row.id}>
                    <td style={{ whiteSpace: "nowrap" }}>{formatAdminDate(row.created_at)}</td>
                    <td className="ops-mono">{row.actor_email || "system"}</td>
                    <td className="ops-mono" style={{ fontWeight: 600 }}>
                      {row.action}
                    </td>
                    <td>
                      <div>{row.entity_type}</div>
                      {row.entity_id && (
                        <div className="ops-mono" style={{ color: "#6f7c77" }}>
                          {row.entity_id.slice(0, 12)}…
                        </div>
                      )}
                    </td>
                    <td>
                      <pre className="ops-pre" style={{ maxWidth: 440 }}>
                        {JSON.stringify(row.metadata, null, 2)}
                      </pre>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </AdminShell>
  );
}
