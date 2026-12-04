"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AdminShell, StatusBadge } from "@/components/admin/admin-shell";
import { adminFetch, formatAdminDate, formatVnd } from "@/lib/admin-client";

interface OverviewData {
  generated_at: string;
  runtime: {
    cms_publication_version: number | null;
    cms_publication_sha256: string | null;
    cms_overlaid_entries: number;
    ai_force_fallback_only: boolean;
    ai_live_authorized: boolean;
    ai_authorization_reason: string;
    email_mode: string;
    commerce_mode: string;
  };
  metrics: {
    customers: { total: number; active: number; suspended: number };
    staff: { active_assigned: number };
    knowledge: {
      drafts: number;
      in_review: number;
      approved_ready: number;
      media_pending: number;
      sources_requiring_attention: number;
    };
    journeys: { saved_journeys: number; active_conversations: number };
    commerce_simulated: {
      label: string;
      orders_total: number;
      orders_paid_demo: number;
      orders_pending: number;
      orders_cancelled: number;
      simulated_paid_total_vnd: number;
      travel_dossiers_generated: number;
    };
    ai_telemetry: {
      recorded_turns: number;
      fallback_turns: number;
      historical_calls_used: number;
      historical_estimated_cost_usd: number;
    };
  };
  warnings: Array<{ severity: string; code: string; message: string }>;
  recent_audit: Array<{
    id: string;
    action: string;
    entity_type: string;
    created_at: string;
    outcome: string;
  }>;
}

export default function AdminOverviewPage() {
  const [data, setData] = useState<OverviewData | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setError(null);
      const res = await adminFetch<OverviewData>("overview");
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải tổng quan vận hành.");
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
      title="Operations Overview"
      subtitle="Toàn cảnh trực tiếp từ PostgreSQL: tài khoản khách hàng, hàng đợi biên tập Travel Knowledge CMS, trạng thái AI, đơn dịch vụ demo và nhật ký kiểm toán."
      actions={
        <button type="button" className="ops-btn ops-btn-secondary" onClick={() => void load()}>
          Làm mới số liệu
        </button>
      }
    >
      {error && (
        <div className="ops-banner" data-tone="danger">
          <span>{error}</span>
        </div>
      )}

      {data && (
        <>
          <div className="ops-banner" data-tone="info">
            <div>
              <strong>Trạng thái biên hệ thống:</strong> CMS Publication{" "}
              <span className="ops-mono">
                {data.runtime.cms_publication_version
                  ? `v${data.runtime.cms_publication_version}`
                  : "Baseline chưa ghi đè"}
              </span>{" "}
              ({data.runtime.cms_overlaid_entries} bản ghi đang hoạt động) · Email:{" "}
              <strong>Local Email Sink</strong> · AI ngoài:{" "}
              <strong>{data.runtime.ai_live_authorized ? "Đã cấp phép" : "Đã khoá (0 chi tiêu mới)"}</strong>{" "}
              · Thương mại: <strong>{data.runtime.commerce_mode}</strong>
            </div>
            <span className="ops-mono" style={{ whiteSpace: "nowrap" }}>
              {formatAdminDate(data.generated_at)}
            </span>
          </div>

          {data.warnings.length > 0 && (
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              {data.warnings.map((w) => (
                <div
                  key={w.code}
                  className="ops-banner"
                  data-tone={w.severity === "attention" ? "warn" : "info"}
                >
                  <span>{w.message}</span>
                  <Link href="/admin/knowledge" className="ops-btn ops-btn-secondary ops-btn-sm">
                    Kiểm tra ngay
                  </Link>
                </div>
              ))}
            </div>
          )}

          <div className="ops-grid-4">
            <div className="ops-card">
              <div className="ops-kpi-label">Tài khoản khách hàng</div>
              <div className="ops-kpi-value">{data.metrics.customers.total}</div>
              <div className="ops-kpi-meta">
                Hoạt động: {data.metrics.customers.active} · Tạm khoá: {data.metrics.customers.suspended}
              </div>
            </div>
            <div className="ops-card">
              <div className="ops-kpi-label">Hàng đợi Travel CMS</div>
              <div className="ops-kpi-value">
                {data.metrics.knowledge.in_review + data.metrics.knowledge.approved_ready}
              </div>
              <div className="ops-kpi-meta">
                Nháp: {data.metrics.knowledge.drafts} · Chờ duyệt: {data.metrics.knowledge.in_review} · Sẵn sàng xuất bản: {data.metrics.knowledge.approved_ready}
              </div>
            </div>
            <div className="ops-card">
              <div className="ops-kpi-label">Đơn dịch vụ mô phỏng</div>
              <div className="ops-kpi-value">{data.metrics.commerce_simulated.orders_total}</div>
              <div className="ops-kpi-meta">
                Đã thanh toán demo: {data.metrics.commerce_simulated.orders_paid_demo} · Tổng mô phỏng:{" "}
                <strong>{formatVnd(data.metrics.commerce_simulated.simulated_paid_total_vnd)}</strong>
              </div>
            </div>
            <div className="ops-card">
              <div className="ops-kpi-label">Hành trình &amp; Hồ sơ PDF</div>
              <div className="ops-kpi-value">{data.metrics.journeys.saved_journeys}</div>
              <div className="ops-kpi-meta">
                Hội thoại: {data.metrics.journeys.active_conversations} · Travel Dossier:{" "}
                {data.metrics.commerce_simulated.travel_dossiers_generated}
              </div>
            </div>
          </div>

          <div className="ops-grid-2">
            <div className="ops-card">
              <div className="ops-card-header">
                <h2 className="ops-card-title">Lối tắt vận hành</h2>
                <StatusBadge
                  status={data.runtime.ai_force_fallback_only ? "warn" : "active"}
                  label={
                    data.runtime.ai_force_fallback_only
                      ? "AI Kill-Switch đang bật"
                      : "Runtime ổn định"
                  }
                />
              </div>
              <div className="ops-grid-2" style={{ gap: 10 }}>
                <Link href="/admin/knowledge" className="ops-btn ops-btn-primary">
                  Quản trị Travel Knowledge CMS
                </Link>
                <Link href="/admin/customers" className="ops-btn ops-btn-secondary">
                  Quản trị khách hàng &amp; Phiên
                </Link>
                <Link href="/admin/staff" className="ops-btn ops-btn-secondary">
                  Nhân sự &amp; Vai trò RBAC
                </Link>
                <Link href="/admin/orders" className="ops-btn ops-btn-secondary">
                  Đơn demo &amp; Travel Dossier
                </Link>
                <Link href="/admin/ai" className="ops-btn ops-btn-secondary">
                  AI Operations &amp; Telemetry
                </Link>
                <Link href="/admin/audit" className="ops-btn ops-btn-secondary">
                  Tra cứu Nhật ký kiểm toán
                </Link>
              </div>
              <p className="ops-kpi-meta" style={{ marginTop: 14, marginBottom: 0 }}>
                {data.metrics.commerce_simulated.label}. Nhân sự đang hoạt động:{" "}
                {data.metrics.staff.active_assigned} · Lượt Concierge ghi nhận:{" "}
                {data.metrics.ai_telemetry.recorded_turns} (fallback:{" "}
                {data.metrics.ai_telemetry.fallback_turns}).
              </p>
            </div>

            <div className="ops-card">
              <div className="ops-card-header">
                <h2 className="ops-card-title">Hoạt động kiểm toán gần nhất</h2>
                <Link href="/admin/audit" className="ops-btn ops-btn-secondary ops-btn-sm">
                  Xem toàn bộ
                </Link>
              </div>
              {data.recent_audit.length === 0 ? (
                <p className="ops-kpi-meta">Chưa có sự kiện kiểm toán hiển thị trong phạm vi quyền hiện tại.</p>
              ) : (
                <div className="ops-table-wrap">
                  <table className="ops-table">
                    <thead>
                      <tr>
                        <th>Hành động</th>
                        <th>Đối tượng</th>
                        <th>Thời điểm</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.recent_audit.map((ev) => (
                        <tr key={ev.id}>
                          <td className="ops-mono">{ev.action}</td>
                          <td>{ev.entity_type}</td>
                          <td>{formatAdminDate(ev.created_at)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </AdminShell>
  );
}
