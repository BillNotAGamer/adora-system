"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AdminModal,
  AdminShell,
  StatusBadge,
  useAdminContext,
} from "@/components/admin/admin-shell";
import {
  ADMIN_PAGE_TITLES,
  adminFetch,
  formatAdminDate,
  hasPermission,
  statusLabel,
} from "@/lib/admin-client";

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
  account_verification_otp: "Mã OTP xác minh",
  welcome_verified: "Chào mừng thành viên",
  password_reset: "Khôi phục mật khẩu",
  password_changed: "Thông báo đổi mật khẩu",
  order_confirmation: "Xác nhận đơn mô phỏng",
  payment_fulfillment: "Bàn giao hồ sơ và biên nhận",
  order_cancellation: "Hủy đơn mô phỏng",
};

const EMAIL_STATUS_LABELS: Record<string, string> = {
  pending: "Chờ gửi",
  processing: statusLabel("processing"),
  retry_scheduled: statusLabel("retry_scheduled"),
  provider_accepted: statusLabel("provider_accepted"),
  delivered: statusLabel("delivered"),
  failed: statusLabel("failed"),
  uncertain_delivery: statusLabel("uncertain_delivery"),
  expired: statusLabel("expired"),
  cancelled: statusLabel("cancelled"),
};

const DELIVERY_MODE_LABELS: Record<string, string> = {
  local_sink: "Lưu nội bộ (chưa gửi đến hộp thư thật)",
  brevo: "Trực tuyến",
  disabled: "Đã tắt",
};

const ATTACHMENT_LABELS: Record<string, string> = {
  travel_dossier: "Hồ sơ hành trình",
  demo_receipt: "Biên nhận mô phỏng",
  sepay_receipt: "Biên nhận VietQR",
};

const EVENT_TYPE_LABELS: Record<string, string> = {
  enqueued: "Đưa vào hàng đợi",
  claimed: "Bắt đầu xử lý",
  provider_accepted: "Dịch vụ gửi đã tiếp nhận",
  delivery_failed: "Gửi thất bại",
  retry_scheduled: "Lên lịch thử lại",
  uncertain_delivery: "Chưa rõ kết quả",
  lease_recovered_requeued: "Khôi phục và xếp lại hàng đợi",
  lease_recovered_uncertain: "Khôi phục, chưa rõ kết quả",
  live_guard_blocked: "Bị chặn bởi giới hạn gửi thử",
  operational_guard_blocked: "Bị chặn bởi giới hạn vận hành",
  attachment_failed: "Lỗi tệp đính kèm",
  attachment_retry_scheduled: "Lên lịch thử lại tệp đính kèm",
  decryption_failed: "Lỗi giải mã nội dung",
  delivery_disabled: "Gửi email đang tắt",
  manual_retry_requested: "Yêu cầu gửi lại thủ công",
  payload_unavailable: "Nội dung không còn",
  skipped_pre_send: "Bỏ qua trước khi gửi",
  manual_reconcile_cancelled: "Đối soát: hủy thư",
  manual_reconcile_failed: "Đối soát: đánh dấu thất bại",
  manual_reconcile_accepted: "Đối soát: đã tiếp nhận",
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
      setError(err instanceof Error ? err.message : "Không thể tải dữ liệu email.");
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
        setFlash("Đã đưa thư trở lại hàng đợi gửi và ghi vào nhật ký kiểm toán.");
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
        setFlash("Đã lưu kết quả đối soát và ghi vào nhật ký kiểm toán.");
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

      {/* Delivery mode and what each status does (and does not) prove */}
      <div className="ops-banner" data-tone="info">
        <div>
          <strong>Chế độ gửi:</strong>{" "}
          {cfg ? (DELIVERY_MODE_LABELS[cfg.email_delivery_mode] ?? "Chưa rõ") : "…"} · Gửi thử thật:{" "}
          <strong>{cfg?.brevo_live_test_enabled ? "Bật (có giới hạn)" : "Tắt"}</strong> · Khóa kết nối:{" "}
          <strong>{cfg?.brevo_api_key_configured ? "Đã cấu hình" : "Chưa cấu hình"}</strong>
          <div style={{ marginTop: 6, fontSize: 13 }}>
            “Đã tiếp nhận” nghĩa là dịch vụ gửi đã nhận yêu cầu, chưa chắc thư đã đến hộp thư. “Đã giao” chỉ được ghi
            khi có xác nhận riêng.
          </div>
        </div>
      </div>

      {/* KPI cards */}
      <div className="ops-kpi-grid" data-testid="admin-email-kpis">
        <div className="ops-card">
          <div className="ops-kpi-label">Tổng thư</div>
          <div className="ops-kpi-value">{q?.total ?? 0}</div>
          <div className="ops-kpi-meta">Phiên bản mẫu: {cfg?.template_version ?? "…"}</div>
        </div>
        <div className="ops-card">
          <div className="ops-kpi-label">Đã tiếp nhận</div>
          <div className="ops-kpi-value">{q?.provider_accepted ?? 0}</div>
          <div className="ops-kpi-meta">Đã giao: {q?.delivered ?? 0}</div>
        </div>
        <div className="ops-card">
          <div className="ops-kpi-label">Đang chờ</div>
          <div className="ops-kpi-value">
            {(q?.pending ?? 0) + (q?.processing ?? 0) + (q?.retry_scheduled ?? 0)}
          </div>
          <div className="ops-kpi-meta">
            Chờ gửi: {q?.pending ?? 0} · Thử lại: {q?.retry_scheduled ?? 0}
          </div>
        </div>
        <div className="ops-card">
          <div className="ops-kpi-label">Cần đối soát</div>
          <div className="ops-kpi-value">
            {(q?.failed ?? 0) + (q?.uncertain_delivery ?? 0)}
          </div>
          <div className="ops-kpi-meta">
            Thất bại: {q?.failed ?? 0} · Chưa rõ: {q?.uncertain_delivery ?? 0}
          </div>
        </div>
        <div className="ops-card">
          <div className="ops-kpi-label">Hạn mức gửi thử</div>
          <div className="ops-kpi-value">
            {quota ? `${quota.live_requests_used} / ${quota.max_requests}` : "—"}
          </div>
          <div className="ops-kpi-meta">
            Người gửi: {cfg?.sender_address_masked ?? "—"}
            {quota?.closed_at ? " · Đã đóng" : ""}
          </div>
        </div>
      </div>

      {/* Persistent delivery history table */}
      <div className="ops-card">
        <div className="ops-card-header">
          <div>
            <h2 className="ops-card-title">Lịch sử gửi email</h2>
            <p className="ops-kpi-meta" style={{ marginTop: 4 }}>
              {privacyNotice ||
                "Địa chỉ người nhận được che một phần; OTP, liên kết đặt lại mật khẩu và nội dung nhạy cảm không bao giờ hiển thị qua giao diện quản trị."}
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
            {Object.entries(EMAIL_STATUS_LABELS).map(([code, label]) => (
              <option key={code} value={code}>
                {label}
              </option>
            ))}
          </select>

          <input
            type="search"
            className="ops-input"
            style={{ maxWidth: 260 }}
            placeholder="Tìm mã thư, email đã che…"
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
                <th>Người nhận</th>
                <th>Trạng thái</th>
                <th>Lần thử / Mã gửi</th>
                <th>Lỗi</th>
                <th>Thao tác</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={7}>Đang tải hàng đợi email…</td>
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
                            Đính kèm ({row.attachment_count}):{" "}
                            {row.attachment_kinds.map((kind) => ATTACHMENT_LABELS[kind] ?? "Tệp khác").join(", ")}
                          </div>
                        )}
                      </td>
                      <td className="ops-mono">{row.recipient_email_masked}</td>
                      <td>
                        <StatusBadge
                          status={row.status}
                          label={EMAIL_STATUS_LABELS[row.status]}
                        />
                      </td>
                      <td>
                        <div>
                          {row.attempt_count}/{row.max_attempts} lần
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
                            <div style={{ fontSize: 12, color: "#9f2020" }} title={row.last_error_code}>
                              Gửi không thành công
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
            <h2 className="ops-card-title">Mẫu email ADORA</h2>
            <p className="ops-kpi-meta" style={{ marginTop: 4 }}>
              Mẫu dùng dữ liệu giả lập để xem trước, không chứa dữ liệu khách hàng thật và không gửi được từ đây.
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
                <div style={{ fontWeight: 600 }}>{tpl.title_vi}</div>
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
                Xem trước mẫu
              </button>
            </div>
          ))}
        </div>
      </div>

      {/* Detail & Events Timeline Modal */}
      <AdminModal
        open={detailOpen}
        title="Chi tiết email"
        onClose={() => setDetailOpen(false)}
      >
        {!detailData ? (
          <p className="ops-kpi-meta">Đang tải thông tin chi tiết…</p>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10, fontSize: 13 }}>
              <div>
                <strong>Mã thư:</strong>{" "}
                <span className="ops-mono">{detailData.message.logical_key}</span>
              </div>
              <div>
                <strong>Trạng thái:</strong>{" "}
                <StatusBadge
                  status={detailData.message.status}
                  label={EMAIL_STATUS_LABELS[detailData.message.status]}
                />
              </div>
              <div>
                <strong>Người nhận:</strong>{" "}
                <span className="ops-mono">{detailData.message.recipient_email_masked}</span>
              </div>
              <div>
                <strong>Nội dung nhạy cảm:</strong>{" "}
                {detailData.message.payload_scrubbed ? "Đã xóa" : "Đang được mã hóa"}
              </div>
              <div>
                <strong>Mã thư của dịch vụ gửi:</strong>{" "}
                <span className="ops-mono">{detailData.message.provider_message_id ?? "—"}</span>
              </div>
              <div>
                <strong>Mã đối chiếu:</strong>{" "}
                <span className="ops-mono">{detailData.message.correlation_id}</span>
              </div>
            </div>

            <div>
              <h3 style={{ fontSize: 14, marginBottom: 8 }}>Lịch sử sự kiện</h3>
              <div className="ops-table-wrap">
                <table className="ops-table">
                  <thead>
                    <tr>
                      <th>Thời điểm</th>
                      <th>Sự kiện</th>
                      <th>Trạng thái sau</th>
                      <th>Chi tiết</th>
                    </tr>
                  </thead>
                  <tbody>
                    {detailData.events.map((ev) => (
                      <tr key={ev.id}>
                        <td style={{ whiteSpace: "nowrap" }}>{formatAdminDate(ev.created_at)}</td>
                        <td title={ev.event_type}>{EVENT_TYPE_LABELS[ev.event_type] ?? "Sự kiện khác"}</td>
                        <td>
                          <StatusBadge status={ev.status_after} label={EMAIL_STATUS_LABELS[ev.status_after]} />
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
            ? "Gửi lại email"
            : "Đối soát thủ công"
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
              <strong>Mã thư:</strong>{" "}
              <span className="ops-mono">{actionTarget.logical_key}</span> · Trạng thái hiện tại:{" "}
              <StatusBadge status={actionTarget.status} label={EMAIL_STATUS_LABELS[actionTarget.status]} />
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
                  Tôi xác nhận đã đối chiếu nhật ký của dịch vụ gửi và chắc chắn thư này chưa được gửi, tránh gửi trùng.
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
                    <option value="mark_cancelled">Hủy thư và xóa nội dung</option>
                    <option value="mark_failed">Đánh dấu thất bại</option>
                    <option value="mark_provider_accepted">Xác nhận đã tiếp nhận</option>
                  </select>
                </label>

                {reconcileResolution === "mark_provider_accepted" && (
                  <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 13 }}>
                    <span>Mã thư của dịch vụ gửi</span>
                    <input
                      type="text"
                      required
                      className="ops-input"
                      placeholder="Dán mã thư từ dịch vụ gửi…"
                      value={reconcileMsgId}
                      onChange={(e) => setReconcileMsgId(e.target.value)}
                    />
                  </label>
                )}
              </>
            )}

            <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 13 }}>
              <span>Lý do (ghi vào nhật ký kiểm toán, tối thiểu 4 ký tự)</span>
              <input
                type="text"
                required
                minLength={4}
                maxLength={300}
                className="ops-input"
                placeholder="Ví dụ: Đã sửa cấu hình gửi thư, cho phép gửi lại…"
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
                    ? "Đưa vào hàng đợi"
                    : "Lưu đối soát"}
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
            ? `Xem trước: ${CATEGORY_LABELS[previewData.category] ?? "Mẫu email"}`
            : "Đang tải mẫu email ADORA…"
        }
        onClose={() => setPreviewOpen(false)}
      >
        {previewLoading || !previewData ? (
          <p className="ops-kpi-meta">Đang tạo bản xem trước…</p>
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
                  Bản HTML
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
                title={`Xem trước HTML ${CATEGORY_LABELS[previewData.category] ?? "mẫu email"}`}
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
      title={ADMIN_PAGE_TITLES["/admin/email"]}
      subtitle="Theo dõi hàng đợi gửi, xử lý lỗi và xem trước mẫu email ADORA."
      requiredPermissions={["email.read"]}
    >
      <EmailOperationsInner />
    </AdminShell>
  );
}
