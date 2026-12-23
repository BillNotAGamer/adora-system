"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AdminShell, StatusBadge } from "@/components/admin/admin-shell";
import {
  ADMIN_PAGE_TITLES,
  adminFetch,
  clusterLabel,
  formatAdminDate,
  formatVnd,
} from "@/lib/admin-client";

interface JourneyRow {
  id: string;
  title: string;
  revision: number;
  owner_email: string | null;
  owner_display_name: string | null;
  cluster: string | null;
  origin: string | null;
  days: number | null;
  travelers: number | null;
  manifest_sha256: string | null;
  linked_orders: Array<{ id: string; status: string; amount_vnd: number }>;
  updated_at: string;
}

export default function AdminJourneysPage() {
  const [items, setItems] = useState<JourneyRow[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await adminFetch<{ items: JourneyRow[] }>("journeys");
      setItems(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải danh sách hành trình đã lưu.");
    }
  }, []);

  useEffect(() => {
    const t = window.setTimeout(() => {
      void load();
    }, 0);
    return () => window.clearTimeout(t);
  }, [load]);

  return (
    <AdminShell
      title={ADMIN_PAGE_TITLES["/admin/journeys"]}
      subtitle="Thông tin tóm tắt hành trình khách đã lưu và đơn hàng liên kết. Chỉ xem, không hiển thị nội dung trò chuyện riêng tư."
      requiredPermissions={["journeys.read"]}
    >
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
                <th>Hành trình</th>
                <th>Chủ sở hữu</th>
                <th>Tuyến / Thời lượng</th>
                <th>Đơn liên kết</th>
                <th>Cập nhật</th>
              </tr>
            </thead>
            <tbody>
              {items.length === 0 ? (
                <tr>
                  <td colSpan={5}>Chưa có hành trình đã lưu trong hệ thống.</td>
                </tr>
              ) : (
                items.map((j) => (
                  <tr key={j.id}>
                    <td>
                      <div style={{ fontWeight: 600 }}>{j.title}</div>
                      <div className="ops-mono" style={{ color: "#6f7c77" }}>
                        bản {j.revision} · {j.manifest_sha256 ? `${j.manifest_sha256.slice(0, 12)}…` : "—"}
                      </div>
                    </td>
                    <td>
                      <div>{j.owner_display_name || "—"}</div>
                      <div className="ops-mono" style={{ color: "#6f7c77" }}>
                        {j.owner_email || "—"}
                      </div>
                    </td>
                    <td>
                      {j.origin || "—"} → {clusterLabel(j.cluster)} · {j.days ?? "—"} ngày ({j.travelers ?? "—"} khách)
                    </td>
                    <td>
                      {j.linked_orders.length === 0 ? (
                        <span className="ops-kpi-meta">Chưa tạo đơn</span>
                      ) : (
                        j.linked_orders.map((o) => (
                          <div key={o.id} style={{ display: "flex", gap: 6, alignItems: "center", marginBottom: 4 }}>
                            <StatusBadge status={o.status} />
                            <span>{formatVnd(o.amount_vnd)}</span>
                          </div>
                        ))
                      )}
                    </td>
                    <td>{formatAdminDate(j.updated_at)}</td>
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
