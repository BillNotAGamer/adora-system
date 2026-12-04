"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AdminModal,
  AdminShell,
  StatusBadge,
  useAdminContext,
} from "@/components/admin/admin-shell";
import {
  adminFetch,
  formatAdminDate,
  formatVnd,
  hasPermission,
} from "@/lib/admin-client";

interface CustomerRow {
  id: string;
  email: string;
  display_name: string;
  status: string;
  email_verified: boolean;
  created_at: string;
  active_sessions: number;
  saved_journeys_count: number;
  orders_count: number;
}

interface CustomerDetail {
  customer: {
    id: string;
    email: string;
    display_name: string;
    status: string;
    email_verified: boolean;
    created_at: string;
    tokens_valid_after: string | null;
    active_conversations_count: number;
    transcript_privacy_notice: string;
  };
  sessions: Array<{
    id: string;
    device_label: string | null;
    created_at: string;
    expires_at: string;
    revoked_at: string | null;
    active: boolean;
  }>;
  saved_journeys: Array<{
    id: string;
    title: string;
    revision: number;
    cluster: string | null;
    days: number | null;
    updated_at: string;
  }>;
  orders: Array<{
    id: string;
    service_sku: string;
    amount_vnd: number;
    status: string;
    created_at: string;
  }>;
  audit_history: Array<{
    id: string;
    action: string;
    created_at: string;
    metadata: Record<string, unknown>;
  }>;
}

function CustomersWorkspace() {
  const { staff } = useAdminContext();
  const [items, setItems] = useState<CustomerRow[]>([]);
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [detail, setDetail] = useState<CustomerDetail | null>(null);
  const [actionModal, setActionModal] = useState<{
    kind: "suspend" | "reactivate" | "revoke";
    customer: CustomerRow;
  } | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);

  const canManage = hasPermission(staff, "customers.manage");
  const canRevoke = hasPermission(staff, "sessions.revoke");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminFetch<{ items: CustomerRow[] }>("customers", {
        query: {
          q: query.trim() || undefined,
          status: statusFilter !== "all" ? statusFilter : undefined,
        },
      });
      setItems(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải danh sách khách hàng.");
    } finally {
      setLoading(false);
    }
  }, [query, statusFilter]);

  useEffect(() => {
    const t = window.setTimeout(() => {
      void load();
    }, 0);
    return () => window.clearTimeout(t);
  }, [load]);

  const inspectCustomer = async (id: string) => {
    setError(null);
    try {
      const res = await adminFetch<CustomerDetail>(`customers/${id}`);
      setDetail(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải chi tiết khách hàng.");
    }
  };

  const executeAction = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!actionModal || reason.trim().length < 4) return;
    setBusy(true);
    setError(null);
    try {
      if (actionModal.kind === "revoke") {
        await adminFetch(`customers/${actionModal.customer.id}/revoke-sessions`, {
          method: "POST",
          body: { reason: reason.trim() },
        });
        setNotice(`Đã thu hồi toàn bộ phiên đăng nhập của ${actionModal.customer.email}.`);
      } else {
        const nextStatus = actionModal.kind === "suspend" ? "suspended" : "active";
        await adminFetch(`customers/${actionModal.customer.id}/status`, {
          method: "POST",
          body: { status: nextStatus, reason: reason.trim() },
        });
        setNotice(
          nextStatus === "suspended"
            ? `Đã tạm khoá tài khoản ${actionModal.customer.email} và thu hồi toàn bộ phiên.`
            : `Đã kích hoạt lại tài khoản ${actionModal.customer.email}.`,
        );
      }
      const inspectedId = detail?.customer.id;
      setActionModal(null);
      setReason("");
      await load();
      if (inspectedId) await inspectCustomer(inspectedId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể thực thi thao tác.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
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
        <div className="ops-card-header">
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap", flex: 1 }}>
            <input
              type="search"
              className="ops-input"
              style={{ maxWidth: 320 }}
              placeholder="Tìm theo email hoặc tên hiển thị…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
            <select
              className="ops-select"
              style={{ maxWidth: 190 }}
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              <option value="all">Tất cả trạng thái</option>
              <option value="active">Đang hoạt động</option>
              <option value="suspended">Đang tạm khoá</option>
            </select>
            <button type="button" className="ops-btn ops-btn-secondary" onClick={() => void load()}>
              Lọc
            </button>
          </div>
          <span className="ops-kpi-meta">Tổng hiển thị: {items.length}</span>
        </div>

        <div className="ops-table-wrap">
          <table className="ops-table">
            <thead>
              <tr>
                <th>Khách hàng</th>
                <th>Trạng thái</th>
                <th>Xác minh email</th>
                <th>Phiên hoạt động</th>
                <th>Hành trình / Đơn</th>
                <th>Ngày tạo</th>
                <th>Thao tác</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={7}>Đang tải danh sách khách hàng…</td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={7}>Chưa có tài khoản khách hàng phù hợp bộ lọc.</td>
                </tr>
              ) : (
                items.map((c) => (
                  <tr key={c.id}>
                    <td>
                      <div style={{ fontWeight: 600 }}>{c.display_name}</div>
                      <div className="ops-mono" style={{ color: "#6f7c77" }}>
                        {c.email}
                      </div>
                    </td>
                    <td>
                      <StatusBadge status={c.status} />
                    </td>
                    <td>
                      <StatusBadge
                        status={c.email_verified ? "verified" : "under_review"}
                        label={c.email_verified ? "Đã xác minh" : "Chưa xác minh"}
                      />
                    </td>
                    <td>{c.active_sessions}</td>
                    <td>
                      {c.saved_journeys_count} hành trình · {c.orders_count} đơn
                    </td>
                    <td>{formatAdminDate(c.created_at)}</td>
                    <td>
                      <div className="ops-actions-row">
                        <button
                          type="button"
                          className="ops-btn ops-btn-secondary ops-btn-sm"
                          onClick={() => void inspectCustomer(c.id)}
                        >
                          Chi tiết
                        </button>
                        {canManage && c.status === "active" && (
                          <button
                            type="button"
                            className="ops-btn ops-btn-danger ops-btn-sm"
                            onClick={() => {
                              setReason("");
                              setActionModal({ kind: "suspend", customer: c });
                            }}
                          >
                            Tạm khoá
                          </button>
                        )}
                        {canManage && c.status === "suspended" && (
                          <button
                            type="button"
                            className="ops-btn ops-btn-primary ops-btn-sm"
                            onClick={() => {
                              setReason("");
                              setActionModal({ kind: "reactivate", customer: c });
                            }}
                          >
                            Mở khoá
                          </button>
                        )}
                        {canRevoke && (
                          <button
                            type="button"
                            className="ops-btn ops-btn-secondary ops-btn-sm"
                            onClick={() => {
                              setReason("");
                              setActionModal({ kind: "revoke", customer: c });
                            }}
                          >
                            Thu hồi phiên
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {detail && (
        <div className="ops-card" data-testid="customer-detail-panel">
          <div className="ops-card-header">
            <div>
              <h2 className="ops-card-title">
                Hồ sơ khách hàng: {detail.customer.display_name} ({detail.customer.email})
              </h2>
              <div className="ops-kpi-meta" style={{ marginTop: 4 }}>
                {detail.customer.transcript_privacy_notice} · Hội thoại hoạt động:{" "}
                {detail.customer.active_conversations_count}
              </div>
            </div>
            <button
              type="button"
              className="ops-btn ops-btn-secondary ops-btn-sm"
              onClick={() => setDetail(null)}
            >
              Đóng hồ sơ
            </button>
          </div>

          <div className="ops-grid-2">
            <div>
              <h3 className="ops-label" style={{ marginBottom: 8 }}>
                Phiên đăng nhập ({detail.sessions.length})
              </h3>
              <div className="ops-table-wrap">
                <table className="ops-table">
                  <thead>
                    <tr>
                      <th>Thiết bị</th>
                      <th>Trạng thái</th>
                      <th>Hết hạn</th>
                    </tr>
                  </thead>
                  <tbody>
                    {detail.sessions.length === 0 ? (
                      <tr>
                        <td colSpan={3}>Chưa có phiên đăng nhập.</td>
                      </tr>
                    ) : (
                      detail.sessions.map((s) => (
                        <tr key={s.id}>
                          <td>{s.device_label || "Trình duyệt web"}</td>
                          <td>
                            <StatusBadge
                              status={s.active ? "active" : "archived"}
                              label={s.active ? "Hoạt động" : "Đã thu hồi/Hết hạn"}
                            />
                          </td>
                          <td>{formatAdminDate(s.expires_at)}</td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>

            <div>
              <h3 className="ops-label" style={{ marginBottom: 8 }}>
                Đơn dịch vụ demo ({detail.orders.length}) &amp; Hành trình ({detail.saved_journeys.length})
              </h3>
              <div className="ops-table-wrap">
                <table className="ops-table">
                  <thead>
                    <tr>
                      <th>SKU / Hành trình</th>
                      <th>Giá trị</th>
                      <th>Trạng thái</th>
                    </tr>
                  </thead>
                  <tbody>
                    {detail.orders.length === 0 && detail.saved_journeys.length === 0 ? (
                      <tr>
                        <td colSpan={3}>Chưa có đơn hàng hoặc hành trình đã lưu.</td>
                      </tr>
                    ) : (
                      <>
                        {detail.orders.map((o) => (
                          <tr key={o.id}>
                            <td className="ops-mono">{o.service_sku}</td>
                            <td>{formatVnd(o.amount_vnd)}</td>
                            <td>
                              <StatusBadge status={o.status} />
                            </td>
                          </tr>
                        ))}
                        {detail.saved_journeys.map((j) => (
                          <tr key={j.id}>
                            <td>
                              {j.title} (r{j.revision})
                            </td>
                            <td>{j.days ? `${j.days} ngày` : "—"}</td>
                            <td>
                              <StatusBadge status="active" label="Đã lưu" />
                            </td>
                          </tr>
                        ))}
                      </>
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>
      )}

      <AdminModal
        open={actionModal !== null}
        title={
          actionModal?.kind === "suspend"
            ? "Tạm khoá tài khoản khách hàng"
            : actionModal?.kind === "reactivate"
              ? "Mở khoá tài khoản khách hàng"
              : "Thu hồi toàn bộ phiên đăng nhập"
        }
        onClose={() => setActionModal(null)}
      >
        {actionModal && (
          <form onSubmit={executeAction} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <p style={{ margin: 0, fontSize: 13.5, color: "#4c5a55" }}>
              Đối tượng: <strong>{actionModal.customer.email}</strong>. Mọi thao tác đều được ghi
              vào nhật ký kiểm toán không thể xoá.
              {actionModal.kind === "suspend" &&
                " Tài khoản bị tạm khoá sẽ lập tức mất hiệu lực JWT và bị thu hồi toàn bộ refresh token."}
            </p>
            <div className="ops-field">
              <label className="ops-label" htmlFor="cust-action-reason">
                Lý do nghiệp vụ (bắt buộc, tối thiểu 4 ký tự)
              </label>
              <textarea
                id="cust-action-reason"
                className="ops-textarea"
                rows={3}
                required
                minLength={4}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Nhập lý do rõ ràng để lưu vào Audit Log…"
              />
            </div>
            <div className="ops-actions-row" style={{ justifyContent: "flex-end" }}>
              <button
                type="button"
                className="ops-btn ops-btn-secondary"
                onClick={() => setActionModal(null)}
              >
                Huỷ
              </button>
              <button
                type="submit"
                disabled={busy || reason.trim().length < 4}
                className={
                  actionModal.kind === "suspend" ? "ops-btn ops-btn-danger" : "ops-btn ops-btn-primary"
                }
              >
                {busy ? "Đang xử lý…" : "Xác nhận thực hiện"}
              </button>
            </div>
          </form>
        )}
      </AdminModal>
    </>
  );
}

export default function AdminCustomersPage() {
  return (
    <AdminShell
      title="Quản trị khách hàng"
      subtitle="Tra cứu tài khoản, kiểm soát trạng thái hoạt động, thu hồi phiên tức thì. Tuyệt đối không hiển thị mật khẩu, token hoặc nội dung hội thoại riêng tư."
      requiredPermissions={["customers.read"]}
    >
      <CustomersWorkspace />
    </AdminShell>
  );
}
