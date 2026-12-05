"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AdminModal,
  AdminShell,
  StatusBadge,
  useAdminContext,
} from "@/components/admin/admin-shell";
import { adminFetch, formatAdminDate, hasPermission } from "@/lib/admin-client";

interface EmailOverviewResponse {
  configuration: {
    email_provider: string;
    email_delivery_mode: string;
    brevo_live_test_enabled: boolean;
    brevo_live_test_max_messages: number;
    brevo_api_key_configured: boolean;
    sender_name: string;
    sender_address_masked: string;
    test_recipient_masked: string | null;
    otp_length: number;
    otp_expiry_seconds: number;
    otp_resend_cooldown_seconds: number;
    otp_max_attempts: number;
    template_version: string;
  };
  live_quota: {
    scope_key: string;
    campaign_id?: string | null;
    live_requests_used: number;
    max_requests: number;
    remaining_requests?: number;
    live_enabled_since: string | null;
    authorized_at?: string | null;
    expires_at?: string | null;
    closed_at?: string | null;
  };
  queue_summary: {
    total: number;
    pending: number;
    processing: number;
    retry_scheduled: number;
    provider_accepted: number;
    delivered: number;
    failed: number;
    uncertain_delivery: number;
    expired: number;
    cancelled: number;
  };
  category_counts: Record<string, number>;
  delivery_semantics_notice: string;
}

interface OutboxMessageRow {
  id: string;
  logical_key: string;
  category: string;
  template_code: string;
  template_version: string;
  recipient_email_masked: string;
  recipient_name: string | null;
  subject: string;
  status: string;
  attempt_count: number;
  max_attempts: number;
  provider_name: string | null;
  provider_message_id: string | null;
  provider_status_code: number | null;
  last_error_code: string | null;
  last_error_redacted: string | null;
  attachment_count: number;
  attachment_kinds: string[];
  payload_scrubbed: boolean;
  correlation_id: string;
  user_id: string | null;
  order_id: string | null;
  created_at: string;
  next_attempt_at: string;
  expires_at: string | null;
  accepted_at: string | null;
  delivered_at: string | null;
  failed_at: string | null;
  updated_at: string;
}

interface OutboxEventRow {
  id: string;
  event_type: string;
  status_after: string;
  attempt_no: number;
  provider_name: string | null;
  provider_message_id: string | null;
  http_status: number | null;
  error_code: string | null;
  detail_redacted: string | null;
  actor_user_id: string | null;
  created_at: string;
}

interface TemplateListItem {
  category: string;
  template_code: string;
  template_version: string;
  title_vi: string;
  description_vi: string;
}

interface TemplatePreviewResponse {
  synthetic_only: boolean;
  category: string;
  template_code: string;
  template_version: string;
  subject: string;
  html_content: string;
  text_content: string;
}

const CATEGORY_LABELS: Record<string, string> = {
  account_verification_otp: "Xác minh OTP 6 chữ số",
  welcome_verified: "Chào mừng thành viên",
  password_reset: "Khôi phục mật khẩu",
  password_changed: "Cảnh báo đổi mật khẩu",
  order_confirmation: "Xác nhận đơn mô phỏng",
  payment_fulfillment: "Bàn giao Dossier & Biên nhận",
  order_cancellation: "Hủy đơn mô phỏng",
};

const STATUS_LABELS: Record<string, string> = {
  pending: "Chờ gửi (pending)",
  processing: "Đang xử lý",
  retry_scheduled: "Chờ thử lại",
  provider_accepted: "Provider đã tiếp nhận",
  delivered: "Đã giao (có đối chứng)",
  failed: "Thất bại",
  uncertain_delivery: "Chưa rõ kết quả",
  expired: "Đã hết hạn",
  cancelled: "Đã hủy",
};

function EmailOperationsInner() {
  const { staff } = useAdminContext();
  const canRetry = hasPermission(staff, "email.retry");
  const canManage = hasPermission(staff, "email.manage");

  const [overview, setOverview] = useState<EmailOverviewResponse | null>(null);
  const [messages, setMessages] = useState<OutboxMessageRow[]>([]);
  const [templates, setTemplates] = useState<TemplateListItem[]>([]);
  const [privacyNotice, setPrivacyNotice] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [searchTerm, setSearchTerm] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [flash, setFlash] = useState<string | null>(null);

  // Detail & audit event timeline modal
  const [detailOpen, setDetailOpen] = useState(false);
  const [detailData, setDetailData] = useState<{
    message: OutboxMessageRow;
    events: OutboxEventRow[];
  } | null>(null);

  // Retry / Reconcile modal
  const [actionTarget, setActionTarget] = useState<OutboxMessageRow | null>(null);
  const [actionMode, setActionMode] = useState<"retry" | "reconcile">("retry");
  const [actionReason, setActionReason] = useState("");
  const [confirmUncertain, setConfirmUncertain] = useState(false);
  const [reconcileResolution, setReconcileResolution] = useState<
    "mark_cancelled" | "mark_failed" | "mark_provider_accepted"
  >("mark_cancelled");
  const [reconcileMsgId, setReconcileMsgId] = useState("");
  const [actionBusy, setActionBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  // Template preview modal
  const [previewOpen, setPreviewOpen] = useState(false);
  const [previewData, setPreviewData] = useState<TemplatePreviewResponse | null>(null);
  const [previewMode, setPreviewMode] = useState<"html" | "text">("html");
  const [previewLoading, setPreviewLoading] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, msgRes, tplRes] = await Promise.all([
        adminFetch<EmailOverviewResponse>("email/overview"),
        adminFetch<{ privacy_notice: string; items: OutboxMessageRow[]; count: number }>(
          "email/messages",
          {
            query: {
              category: categoryFilter || undefined,
              status: statusFilter || undefined,
              q: searchTerm.trim() || undefined,
              limit: 80,
            },
          },
        ),
        adminFetch<{ items: TemplateListItem[] }>("email/templates"),
      ]);
      setOverview(ov);
      setMessages(msgRes.items);
      setPrivacyNotice(msgRes.privacy_notice);
      setTemplates(tplRes.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải dữ liệu vận hành Email.");
    } finally {
      setLoading(false);
    }
  }, [categoryFilter, statusFilter, searchTerm]);

  useEffect(() => {
    const t = window.setTimeout(() => {
      void loadAll();
    }, 0);
    return () => window.clearTimeout(t);
  }, [loadAll]);

  const openDetail = async (id: string) => {
    setDetailOpen(true);
    setDetailData(null);
    try {
      const data = await adminFetch<{ message: OutboxMessageRow; events: OutboxEventRow[] }>(
        `email/messages/${id}`,
      );
      setDetailData(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải chi tiết thư.");
      setDetailOpen(false);
    }
  };

  const openTemplatePreview = async (category: string) => {
    setPreviewOpen(true);
    setPreviewLoading(true);
    setPreviewMode("html");
    setPreviewData(null);
    try {
      const data = await adminFetch<TemplatePreviewResponse>(
        `email/templates/${category}/preview`,
      );
      setPreviewData(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải bản xem trước mẫu email.");
      setPreviewOpen(false);
    } finally {
      setPreviewLoading(false);
    }
  };

  const submitOperatorAction = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!actionTarget) return;
    setActionBusy(true);
    setActionError(null);
    try {
      if (actionMode === "retry") {
        await adminFetch(`email/messages/${actionTarget.id}/retry`, {
          method: "POST",
          body: {
            reason: actionReason.trim(),
            confirm_uncertain_reconciliation: confirmUncertain,
          },
        });
        setFlash(`Đã đưa thư ${actionTarget.logical_key} trở lại hàng đợi gửi (audit đã ghi nhận).`);
      } else {
        await adminFetch(`email/messages/${actionTarget.id}/reconcile`, {
          method: "POST",
          body: {
            resolution: reconcileResolution,
            reason: actionReason.trim(),
            ...(reconcileResolution === "mark_provider_accepted"
              ? { provider_message_id: reconcileMsgId.trim() }
              : {}),
          },
        });
        setFlash(`Đã đối soát thủ công thư ${actionTarget.logical_key} thành công.`);
      }
      setActionTarget(null);
      setActionReason("");
      setConfirmUncertain(false);
      setReconcileMsgId("");
      await loadAll();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Thao tác không thành công.");
    } finally {
      setActionBusy(false);
    }
  };

  const cfg = overview?.configuration;
  const q = overview?.queue_summary;
  const quota = overview?.live_quota;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }} data-testid="admin-email-ops">
      {error && (
        <div className="ops-banner" data-tone="danger" role="alert">
          <span>{error}</span>
        </div>
      )}
      {flash && (
        <div className="ops-banner" data-tone="success" role="status" data-testid="admin-email-flash">
          <span>{flash}</span>
          <button
            type="button"
            className="ops-btn ops-btn-secondary ops-btn-sm"
            onClick={() => setFlash(null)}
          >
            Ẩn
          </button>
        </div>
      )}

      {/* Honest delivery semantics & safety guard banner */}
      <div className="ops-banner" data-tone="info">
        <div>
          <strong>Chế độ gửi hiện tại:</strong>{" "}
          <span className="ops-mono">{cfg?.email_delivery_mode ?? "…"}</span> · Nhà cung cấp:{" "}
          <span className="ops-mono">{cfg?.email_provider ?? "brevo"}</span> · Live Test:{" "}
          <strong>{cfg?.brevo_live_test_enabled ? "BẬT (Có giới hạn)" : "TẮT (An toàn cục bộ)"}</strong> ·
          Khóa API Brevo:{" "}
          <strong>{cfg?.brevo_api_key_configured ? "Đã nạp cấu hình" : "Chưa cấu hình"}</strong>
          <div style={{ marginTop: 6, fontSize: 13 }}>
            {overview?.delivery_semantics_notice ||
              "provider_accepted phản ánh nhà cung cấp đã tiếp nhận yêu cầu (HTTP 201 + messageId), khác với xác nhận đã vào hộp thư đến (delivered)."}
          </div>
        </div>
      </div>

      {/* KPI cards */}
      <div className="ops-kpi-grid" data-testid="admin-email-kpis">
        <div className="ops-card">
          <div className="ops-kpi-label">Tổng thư trong Outbox</div>
          <div className="ops-kpi-value">{q?.total ?? 0}</div>
          <div className="ops-kpi-meta">Phiên bản mẫu: {cfg?.template_version ?? "…"}</div>
        </div>
        <div className="ops-card">
          <div className="ops-kpi-label">Provider Accepted</div>
          <div className="ops-kpi-value">{q?.provider_accepted ?? 0}</div>
          <div className="ops-kpi-meta">Delivered (đối chứng): {q?.delivered ?? 0}</div>
        </div>
        <div className="ops-card">
          <div className="ops-kpi-label">Đang chờ / Lên lịch lại</div>
          <div className="ops-kpi-value">
            {(q?.pending ?? 0) + (q?.processing ?? 0) + (q?.retry_scheduled ?? 0)}
          </div>
          <div className="ops-kpi-meta">
            pending: {q?.pending ?? 0} · retry: {q?.retry_scheduled ?? 0}
          </div>
        </div>
        <div className="ops-card">
          <div className="ops-kpi-label">Lỗi / Cần đối soát</div>
          <div className="ops-kpi-value">
            {(q?.failed ?? 0) + (q?.uncertain_delivery ?? 0)}
          </div>
          <div className="ops-kpi-meta">
            failed: {q?.failed ?? 0} · uncertain: {q?.uncertain_delivery ?? 0}
          </div>
        </div>
        <div className="ops-card">
          <div className="ops-kpi-label">Hạn mức Live Test (Bền vững)</div>
          <div className="ops-kpi-value">
            {quota?.live_requests_used ?? 0} / {quota?.max_requests ?? 5}
          </div>
          <div className="ops-kpi-meta">
            Người gửi: {cfg?.sender_address_masked ?? "—"}
            {quota?.campaign_id ? ` · ${quota.campaign_id}` : ""}
            {quota?.closed_at ? " · ĐÃ ĐÓNG" : ""}
          </div>
        </div>
      </div>

      {/* Persistent delivery history table */}
      <div className="ops-card">
        <div className="ops-card-header">
          <div>
            <h2 className="ops-card-title">Lịch sử Transactional Outbox (PostgreSQL)</h2>
            <p className="ops-kpi-meta" style={{ marginTop: 4 }}>
              {privacyNotice ||
                "Địa chỉ người nhận được che mờ; OTP, liên kết đặt lại mật khẩu và nội dung nhạy cảm không bao giờ lộ ra giao diện quản trị."}
            </p>
          </div>
          <button
            type="button"
            className="ops-btn ops-btn-secondary ops-btn-sm"
            onClick={() => void loadAll()}
          >
            Làm mới
          </button>
        </div>

        <div className="ops-actions-row" style={{ marginBottom: 14, flexWrap: "wrap" }}>
          <select
            aria-label="Lọc theo nhóm email"
            className="ops-input"
            style={{ maxWidth: 230 }}
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            data-testid="email-filter-category"
          >
            <option value="">Tất cả nhóm email</option>
            {Object.entries(CATEGORY_LABELS).map(([code, label]) => (
              <option key={code} value={code}>
                {label}
              </option>
            ))}
          </select>

          <select
            aria-label="Lọc theo trạng thái gửi"
            className="ops-input"
            style={{ maxWidth: 220 }}
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            data-testid="email-filter-status"
          >
            <option value="">Tất cả trạng thái</option>
            {Object.entries(STATUS_LABELS).map(([code, label]) => (
              <option key={code} value={code}>
                {label}
              </option>
            ))}
          </select>

          <input
            type="search"
            className="ops-input"
            style={{ maxWidth: 260 }}
            placeholder="Tìm logical key, email che mờ, messageId…"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            data-testid="email-filter-search"
          />

          <button
            type="button"
            className="ops-btn ops-btn-primary ops-btn-sm"
            onClick={() => void loadAll()}
          >
            Lọc dữ liệu
          </button>
        </div>

        <div className="ops-table-wrap">
          <table className="ops-table" data-testid="admin-email-table">
            <thead>
              <tr>
                <th>Thời điểm</th>
                <th>Nhóm &amp; Tiêu đề</th>
                <th>Người nhận (Che mờ)</th>
                <th>Trạng thái</th>
                <th>Lần thử / Provider ID</th>
                <th>Lỗi đã che mờ</th>
                <th>Thao tác</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={7}>Đang tải hàng đợi Transactional Email…</td>
                </tr>
              ) : messages.length === 0 ? (
                <tr>
                  <td colSpan={7}>Chưa có thư nào phù hợp với bộ lọc hiện tại.</td>
                </tr>
              ) : (
                messages.map((row) => {
                  const canRetryRow =
                    canRetry &&
                    !row.payload_scrubbed &&
                    ["failed", "retry_scheduled", "uncertain_delivery"].includes(row.status);
                  const canReconcileRow =
                    canManage &&
                    ["uncertain_delivery", "failed", "retry_scheduled", "pending"].includes(
                      row.status,
                    );
                  return (
                    <tr key={row.id} data-testid={`email-row-${row.category}`}>
                      <td style={{ whiteSpace: "nowrap" }}>{formatAdminDate(row.created_at)}</td>
                      <td>
                        <div style={{ fontWeight: 600 }}>
                          {CATEGORY_LABELS[row.category] ?? row.category}
                        </div>
                        <div className="ops-kpi-meta" style={{ maxWidth: 280 }}>
                          {row.subject}
                        </div>
                        {row.attachment_count > 0 && (
                          <div className="ops-kpi-meta" style={{ marginTop: 2 }}>
                            Đính kèm ({row.attachment_count}): {row.attachment_kinds.join(", ")}
                          </div>
                        )}
                      </td>
                      <td className="ops-mono">{row.recipient_email_masked}</td>
                      <td>
                        <StatusBadge
                          status={row.status}
                          label={STATUS_LABELS[row.status] ?? row.status}
                        />
                      </td>
                      <td>
                        <div>
                          {row.attempt_count}/{row.max_attempts} · {row.provider_name ?? "—"}
                        </div>
                        {row.provider_message_id && (
                          <div className="ops-mono" style={{ fontSize: 11, color: "#6f7c77" }}>
                            {row.provider_message_id.slice(0, 26)}
                            {row.provider_message_id.length > 26 ? "…" : ""}
                          </div>
                        )}
                      </td>
                      <td style={{ maxWidth: 220 }}>
                        {row.last_error_code ? (
                          <div>
                            <div className="ops-mono" style={{ fontSize: 12, color: "#9f2020" }}>
                              {row.last_error_code}
                            </div>
                            {row.last_error_redacted && (
                              <div className="ops-kpi-meta">{row.last_error_redacted}</div>
                            )}
                          </div>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td>
                        <div className="ops-actions-row">
                          <button
                            type="button"
                            className="ops-btn ops-btn-secondary ops-btn-sm"
                            onClick={() => void openDetail(row.id)}
                          >
                            Chi tiết
                          </button>
                          {canRetryRow && (
                            <button
                              type="button"
                              className="ops-btn ops-btn-primary ops-btn-sm"
                              data-testid={`email-retry-btn-${row.id}`}
                              onClick={() => {
                                setActionTarget(row);
                                setActionMode("retry");
                                setActionReason("");
                                setConfirmUncertain(false);
                                setActionError(null);
                              }}
                            >
                              Thử lại
                            </button>
                          )}
                          {canReconcileRow && (
                            <button
                              type="button"
                              className="ops-btn ops-btn-secondary ops-btn-sm"
                              data-testid={`email-reconcile-btn-${row.id}`}
                              onClick={() => {
                                setActionTarget(row);
                                setActionMode("reconcile");
                                setActionReason("");
                                setReconcileResolution("mark_cancelled");
                                setReconcileMsgId("");
                                setActionError(null);
                              }}
                            >
                              Đối soát
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Versioned ADORA Branded Templates Preview Gallery */}
      <div className="ops-card" data-testid="admin-email-templates">
        <div className="ops-card-header">
          <div>
            <h2 className="ops-card-title">Mẫu Email giao dịch chuẩn thương hiệu ADORA</h2>
            <p className="ops-kpi-meta" style={{ marginTop: 4 }}>
              Quản lý theo phiên bản trong mã nguồn ({cfg?.template_version ?? "adora-email-v1.0.0"}).
              Xem trước sử dụng dữ liệu tổng hợp an toàn, không chứa dữ liệu khách hàng thật và không cho gửi tùy ý.
            </p>
          </div>
        </div>

        <div className="ops-kpi-grid">
          {templates.map((tpl) => (
            <div
              key={tpl.category}
              style={{
                border: "1px solid var(--ops-border)",
                borderRadius: 10,
                padding: 14,
                background: "var(--ops-surface-subtle)",
                display: "flex",
                flexDirection: "column",
                justifyContent: "space-between",
                gap: 10,
              }}
            >
              <div>
                <div className="ops-mono" style={{ fontSize: 11, color: "var(--ops-gold)" }}>
                  {tpl.category}
                </div>
                <div style={{ fontWeight: 600, marginTop: 4 }}>{tpl.title_vi}</div>
                <p className="ops-kpi-meta" style={{ marginTop: 6 }}>
                  {tpl.description_vi}
                </p>
              </div>
              <button
                type="button"
                className="ops-btn ops-btn-secondary ops-btn-sm"
                data-testid={`preview-template-${tpl.category}`}
                onClick={() => void openTemplatePreview(tpl.category)}
              >
                Xem trước mẫu HTML / Text
              </button>
            </div>
          ))}
        </div>
      </div>

      {/* Detail & Events Timeline Modal */}
      <AdminModal
        open={detailOpen}
        title="Chi tiết Outbox & Nhật ký sự kiện gửi"
        onClose={() => setDetailOpen(false)}
      >
        {!detailData ? (
          <p className="ops-kpi-meta">Đang tải thông tin chi tiết…</p>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10, fontSize: 13 }}>
              <div>
                <strong>Logical Key:</strong>{" "}
                <span className="ops-mono">{detailData.message.logical_key}</span>
              </div>
              <div>
                <strong>Trạng thái:</strong>{" "}
                <StatusBadge
                  status={detailData.message.status}
                  label={STATUS_LABELS[detailData.message.status] ?? detailData.message.status}
                />
              </div>
              <div>
                <strong>Người nhận (che mờ):</strong>{" "}
                <span className="ops-mono">{detailData.message.recipient_email_masked}</span>
              </div>
              <div>
                <strong>Payload đã xóa sau khi gửi:</strong>{" "}
                {detailData.message.payload_scrubbed ? "Có (An toàn)" : "Đang mã hóa AES-256-GCM"}
              </div>
              <div>
                <strong>Provider Message ID:</strong>{" "}
                <span className="ops-mono">{detailData.message.provider_message_id ?? "—"}</span>
              </div>
              <div>
                <strong>Correlation ID:</strong>{" "}
                <span className="ops-mono">{detailData.message.correlation_id}</span>
              </div>
            </div>

            <div>
              <h3 style={{ fontSize: 14, marginBottom: 8 }}>Dòng thời gian sự kiện (Append-Only)</h3>
              <div className="ops-table-wrap">
                <table className="ops-table">
                  <thead>
                    <tr>
                      <th>Thời điểm</th>
                      <th>Sự kiện</th>
                      <th>Trạng thái sau</th>
                      <th>Chi tiết đã che mờ</th>
                    </tr>
                  </thead>
                  <tbody>
                    {detailData.events.map((ev) => (
                      <tr key={ev.id}>
                        <td style={{ whiteSpace: "nowrap" }}>{formatAdminDate(ev.created_at)}</td>
                        <td className="ops-mono">{ev.event_type}</td>
                        <td>
                          <StatusBadge status={ev.status_after} />
                        </td>
                        <td>{ev.detail_redacted ?? ev.error_code ?? "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}
      </AdminModal>

      {/* Retry / Reconcile Operator Modal */}
      <AdminModal
        open={Boolean(actionTarget)}
        title={
          actionMode === "retry"
            ? "Xác nhận gửi lại thư giao dịch (Audit bắt buộc)"
            : "Đối soát trạng thái thư thủ công (Audit bắt buộc)"
        }
        onClose={() => setActionTarget(null)}
      >
        {actionTarget && (
          <form
            onSubmit={submitOperatorAction}
            style={{ display: "flex", flexDirection: "column", gap: 12 }}
            data-testid="admin-email-action-form"
          >
            <div style={{ fontSize: 13 }}>
              <strong>Logical Key:</strong>{" "}
              <span className="ops-mono">{actionTarget.logical_key}</span> · Trạng thái hiện tại:{" "}
              <StatusBadge status={actionTarget.status} />
            </div>

            {actionError && (
              <div className="ops-banner" data-tone="danger" role="alert">
                <span>{actionError}</span>
              </div>
            )}

            {actionMode === "retry" && actionTarget.status === "uncertain_delivery" && (
              <label style={{ display: "flex", alignItems: "flex-start", gap: 8, fontSize: 13 }}>
                <input
                  type="checkbox"
                  checked={confirmUncertain}
                  onChange={(e) => setConfirmUncertain(e.target.checked)}
                  data-testid="confirm-uncertain-checkbox"
                />
                <span>
                  Tôi xác nhận đã đối chiếu nhật ký Brevo và chắc chắn thư này chưa được gửi để tránh gửi trùng lặp.
                </span>
              </label>
            )}

            {actionMode === "reconcile" && (
              <>
                <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 13 }}>
                  <span>Kết quả đối soát</span>
                  <select
                    className="ops-input"
                    value={reconcileResolution}
                    onChange={(e) =>
                      setReconcileResolution(
                        e.target.value as
                          | "mark_cancelled"
                          | "mark_failed"
                          | "mark_provider_accepted",
                      )
                    }
                    data-testid="reconcile-resolution-select"
                  >
                    <option value="mark_cancelled">Hủy bỏ &amp; xóa payload (mark_cancelled)</option>
                    <option value="mark_failed">Đánh dấu thất bại vĩnh viễn (mark_failed)</option>
                    <option value="mark_provider_accepted">
                      Xác nhận Brevo đã tiếp nhận (mark_provider_accepted)
                    </option>
                  </select>
                </label>

                {reconcileResolution === "mark_provider_accepted" && (
                  <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 13 }}>
                    <span>Brevo Provider Message ID</span>
                    <input
                      type="text"
                      required
                      className="ops-input"
                      placeholder="<2026...@smtp-relay.mailin.fr>"
                      value={reconcileMsgId}
                      onChange={(e) => setReconcileMsgId(e.target.value)}
                    />
                  </label>
                )}
              </>
            )}

            <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 13 }}>
              <span>Lý do vận hành (ghi vào Audit Log, tối thiểu 4 ký tự)</span>
              <input
                type="text"
                required
                minLength={4}
                maxLength={300}
                className="ops-input"
                placeholder="Ví dụ: Đã cập nhật IP hợp lệ trên Brevo, cho phép gửi lại…"
                value={actionReason}
                onChange={(e) => setActionReason(e.target.value)}
                data-testid="email-action-reason"
              />
            </label>

            <div className="ops-actions-row" style={{ justifyContent: "flex-end" }}>
              <button
                type="button"
                className="ops-btn ops-btn-secondary"
                onClick={() => setActionTarget(null)}
              >
                Hủy
              </button>
              <button
                type="submit"
                disabled={actionBusy || actionReason.trim().length < 4}
                className="ops-btn ops-btn-primary"
                data-testid="email-action-submit"
              >
                {actionBusy
                  ? "Đang xử lý…"
                  : actionMode === "retry"
                    ? "Xác nhận đưa vào hàng đợi"
                    : "Lưu kết quả đối soát"}
              </button>
            </div>
          </form>
        )}
      </AdminModal>

      {/* Synthetic Branded Template Preview Modal */}
      <AdminModal
        open={previewOpen}
        title={
          previewData
            ? `Xem trước mẫu (Dữ liệu giả lập): ${CATEGORY_LABELS[previewData.category] ?? previewData.category}`
            : "Đang tải mẫu email ADORA…"
        }
        onClose={() => setPreviewOpen(false)}
      >
        {previewLoading || !previewData ? (
          <p className="ops-kpi-meta">Đang kết xuất mẫu email…</p>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
              <div style={{ fontSize: 13 }}>
                <strong>Tiêu đề:</strong> {previewData.subject}
              </div>
              <div className="ops-actions-row">
                <button
                  type="button"
                  className={`ops-btn ops-btn-sm ${previewMode === "html" ? "ops-btn-primary" : "ops-btn-secondary"}`}
                  onClick={() => setPreviewMode("html")}
                >
                  Bản HTML thương hiệu
                </button>
                <button
                  type="button"
                  className={`ops-btn ops-btn-sm ${previewMode === "text" ? "ops-btn-primary" : "ops-btn-secondary"}`}
                  onClick={() => setPreviewMode("text")}
                >
                  Bản Plain Text
                </button>
              </div>
            </div>

            {previewMode === "html" ? (
              <iframe
                title={`Xem trước HTML ${previewData.category}`}
                srcDoc={previewData.html_content}
                sandbox=""
                style={{
                  width: "100%",
                  height: 520,
                  border: "1px solid var(--ops-border)",
                  borderRadius: 8,
                  background: "#FAF8F1",
                }}
                data-testid="template-preview-iframe"
              />
            ) : (
              <pre
                style={{
                  whiteSpace: "pre-wrap",
                  fontSize: 12.5,
                  lineHeight: 1.6,
                  background: "#faf8f4",
                  border: "1px solid var(--ops-border)",
                  borderRadius: 8,
                  padding: 16,
                  maxHeight: 520,
                  overflowY: "auto",
                  margin: 0,
                }}
              >
                {previewData.text_content}
              </pre>
            )}
          </div>
        )}
      </AdminModal>
    </div>
  );
}

export default function AdminEmailOperationsPage() {
  return (
    <AdminShell
      title="Vận hành Email giao dịch (Brevo)"
      subtitle="Giám sát hàng đợi Transactional Outbox, hạn mức gửi thực, đối soát lỗi gửi và xem trước các mẫu email thương hiệu ADORA."
      requiredPermissions={["email.read"]}
    >
      <EmailOperationsInner />
    </AdminShell>
  );
}
