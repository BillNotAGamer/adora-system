"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AdminShell, StatusBadge } from "@/components/admin/admin-shell";
import {
  ADMIN_PAGE_TITLES,
  COMMERCE_MODE_LABELS,
  EMAIL_PROFILE_LABELS,
  adminFetch,
  auditActionLabel,
  entityLabel,
  formatAdminDate,
  formatVnd,
} from "@/lib/admin-client";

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
      orders_paid_vietqr?: number;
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

function warningView(
  warning: OverviewData["warnings"][number],
  knowledge: OverviewData["metrics"]["knowledge"],
): { text: string; href: string; cta: string } {
  switch (warning.code) {
    case "ai_kill_switch_active":
      return {
        text: "AI đang tắt khẩn cấp. Trợ lý ADORA chỉ trả lời bằng dữ liệu nội bộ.",
        href: "/admin/settings",
        cta: "Mở cài đặt",
      };
    case "cms_review_queue":
      return {
        text: `${knowledge.in_review} bản biên tập đang chờ người khác duyệt.`,
        href: "/admin/knowledge",
        cta: "Duyệt bản nháp",
      };
    case "cms_publish_ready":
      return {
        text: `${knowledge.approved_ready} bản đã duyệt, sẵn sàng xuất bản.`,
        href: "/admin/knowledge",
        cta: "Mở kho tri thức",
      };
    default:
      return { text: warning.message, href: "/admin/knowledge", cta: "Mở kho tri thức" };
  }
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
      title={ADMIN_PAGE_TITLES["/admin"]}
      subtitle="Khách hàng, hàng chờ nội dung, AI, đơn hàng và nhật ký kiểm toán."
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
              <strong>Trạng thái hệ thống:</strong> Nội dung:{" "}
              <span className="ops-mono">
                {data.runtime.cms_publication_version
                  ? `v${data.runtime.cms_publication_version}`
                  : "Bản gốc"}
              </span>{" "}
              ({data.runtime.cms_overlaid_entries} mục đã chỉnh sửa) ·{" "}
              Email: <strong>{EMAIL_PROFILE_LABELS[data.runtime.email_mode] ?? "Chưa rõ"}</strong>{" "}
              · AI ngoài: <strong>{data.runtime.ai_live_authorized ? "Đã cấp phép" : "Đang tắt"}</strong> · Thanh toán:{" "}
              <strong>{COMMERCE_MODE_LABELS[data.runtime.commerce_mode] ?? "Chưa rõ"}</strong>
              {data.runtime.email_mode === "local_sink" && (
                <div className="ops-kpi-meta">Email và mã OTP chưa được gửi đến hộp thư thật.</div>
              )}
            </div>
            <span className="ops-mono" style={{ whiteSpace: "nowrap" }}>
              {formatAdminDate(data.generated_at)}
            </span>
          </div>

          {data.warnings.length > 0 && (
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              {data.warnings.map((w) => {
                const view = warningView(w, data.metrics.knowledge);
                return (
                  <div
                    key={w.code}
                    className="ops-banner"
                    data-tone={w.severity === "attention" ? "warn" : "info"}
                  >
                    <span>{view.text}</span>
                    <Link href={view.href} className="ops-btn ops-btn-secondary ops-btn-sm">
                      {view.cta}
                    </Link>
                  </div>
                );
              })}
            </div>
          )}

          <div className="ops-grid-4">
            <div className="ops-card">
              <div className="ops-kpi-label">Khách hàng</div>
              <div className="ops-kpi-value">{data.metrics.customers.total}</div>
              <div className="ops-kpi-meta">
                Hoạt động: {data.metrics.customers.active} · Tạm khóa: {data.metrics.customers.suspended}
              </div>
            </div>
            <div className="ops-card">
              <div className="ops-kpi-label">Nội dung chờ xử lý</div>
              <div className="ops-kpi-value">
                {data.metrics.knowledge.in_review + data.metrics.knowledge.approved_ready}
              </div>
              <div className="ops-kpi-meta">
                Nháp: {data.metrics.knowledge.drafts} · Chờ duyệt: {data.metrics.knowledge.in_review} · Sẵn sàng xuất bản: {data.metrics.knowledge.approved_ready}
              </div>
            </div>
            <div className="ops-card">
              <div className="ops-kpi-label">Đơn hàng</div>
              <div className="ops-kpi-value">{data.metrics.commerce_simulated.orders_total}</div>
              <div className="ops-kpi-meta">
                Đã nhận VietQR: {data.metrics.commerce_simulated.orders_paid_vietqr ?? "—"} · Đơn mô phỏng đã hoàn tất:{" "}
                {data.metrics.commerce_simulated.orders_paid_demo} · Tổng mô phỏng:{" "}
                <strong>{formatVnd(data.metrics.commerce_simulated.simulated_paid_total_vnd)}</strong>
              </div>
            </div>
            <div className="ops-card">
              <div className="ops-kpi-label">Hành trình &amp; Hồ sơ PDF</div>
              <div className="ops-kpi-value">{data.metrics.journeys.saved_journeys}</div>
              <div className="ops-kpi-meta">
                Hội thoại: {data.metrics.journeys.active_conversations} · Hồ sơ PDF:{" "}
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
                      ? "AI đang tắt"
                      : "Đang ổn định"
                  }
                />
              </div>
              <div className="ops-grid-2" style={{ gap: 10 }}>
                <Link href="/admin/knowledge" className="ops-btn ops-btn-primary">
                  {ADMIN_PAGE_TITLES["/admin/knowledge"]}
                </Link>
                <Link href="/admin/customers" className="ops-btn ops-btn-secondary">
                  {ADMIN_PAGE_TITLES["/admin/customers"]}
                </Link>
                <Link href="/admin/staff" className="ops-btn ops-btn-secondary">
                  {ADMIN_PAGE_TITLES["/admin/staff"]}
                </Link>
                <Link href="/admin/orders" className="ops-btn ops-btn-secondary">
                  {ADMIN_PAGE_TITLES["/admin/orders"]}
                </Link>
                <Link href="/admin/ai" className="ops-btn ops-btn-secondary">
                  {ADMIN_PAGE_TITLES["/admin/ai"]}
                </Link>
                <Link href="/admin/audit" className="ops-btn ops-btn-secondary">
                  {ADMIN_PAGE_TITLES["/admin/audit"]}
                </Link>
              </div>
              <p className="ops-kpi-meta" style={{ marginTop: 14, marginBottom: 0 }}>
                Tổng mô phỏng không phải doanh thu thật. Nhân sự đang hoạt động:{" "}
                {data.metrics.staff.active_assigned} · Lượt Trợ lý ADORA:{" "}
                {data.metrics.ai_telemetry.recorded_turns} (dự phòng:{" "}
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
                <p className="ops-kpi-meta">Chưa có sự kiện nào trong phạm vi quyền của bạn.</p>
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
                          <td>{auditActionLabel(ev.action)}</td>
                          <td>{entityLabel(ev.entity_type)}</td>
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
