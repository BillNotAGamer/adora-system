"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AdminShell } from "@/components/admin/admin-shell";
import {
  ADMIN_PAGE_TITLES,
  adminFetch,
  auditActionLabel,
  entityLabel,
  formatAdminDate,
} from "@/lib/admin-client";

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
  const [actionFilter, setActionFilter] = useState("");
  const [entityFilter, setEntityFilter] = useState("");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const res = await adminFetch<{ items: AuditRow[] }>("audit", {
        query: {
          action: actionFilter.trim() || undefined,
          entity_type: entityFilter.trim() || undefined,
          limit: 120,
        },
      });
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
      title={ADMIN_PAGE_TITLES["/admin/audit"]}
      subtitle="Các thao tác nhạy cảm đã tự động ẩn thông tin mật. Không thể sửa hoặc xóa."
      requiredPermissions={["audit.read"]}
    >
      <div className="ops-banner" data-tone="info">
        <span>Nhật ký chỉ đọc. Mật khẩu và mã bí mật được ẩn trước khi hiển thị.</span>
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
              placeholder="Lọc hành động theo mã (vd: cms.)…"
              value={actionFilter}
              onChange={(e) => setActionFilter(e.target.value)}
            />
            <input
              type="search"
              className="ops-input"
              style={{ maxWidth: 220 }}
              placeholder="Mã loại đối tượng…"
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
                <th>Người thực hiện</th>
                <th>Hành động</th>
                <th>Đối tượng</th>
                <th>Chi tiết (đã ẩn thông tin mật)</th>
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
                    <td className="ops-mono">{row.actor_email || "Hệ thống"}</td>
                    <td style={{ fontWeight: 600 }} title={row.action}>
                      {auditActionLabel(row.action)}
                    </td>
                    <td>
                      <div>{entityLabel(row.entity_type)}</div>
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
