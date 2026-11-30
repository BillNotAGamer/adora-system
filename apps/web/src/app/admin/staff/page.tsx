"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AdminModal,
  AdminShell,
  StatusBadge,
  useAdminContext,
} from "@/components/admin/admin-shell";
import {
  ROLE_LABELS,
  adminFetch,
  formatAdminDate,
  hasPermission,
} from "@/lib/admin-client";

interface StaffRow {
  id: string;
  email: string;
  display_name: string;
  status: string;
  roles: string[];
  permissions: string[];
  active_admin_sessions: number;
  created_at: string;
}

const ALL_ROLE_CODES = ["super_admin", "operations_manager", "content_editor", "customer_support"];

function StaffWorkspace() {
  const { staff } = useAdminContext();
  const canManage = hasPermission(staff, "staff.manage");

  const [items, setItems] = useState<StaffRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [createOpen, setCreateOpen] = useState(false);
  const [newEmail, setNewEmail] = useState("");
  const [newName, setNewName] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newRoles, setNewRoles] = useState<string[]>(["content_editor"]);
  const [newReason, setNewReason] = useState("");

  const [roleModal, setRoleModal] = useState<StaffRow | null>(null);
  const [editRoles, setEditRoles] = useState<string[]>([]);
  const [editReason, setEditReason] = useState("");

  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminFetch<{ items: StaffRow[] }>("staff");
      setItems(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải danh sách nhân sự.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const t = window.setTimeout(() => {
      void load();
    }, 0);
    return () => window.clearTimeout(t);
  }, [load]);

  const toggleRole = (list: string[], setList: (v: string[]) => void, code: string) => {
    setList(list.includes(code) ? list.filter((r) => r !== code) : [...list, code]);
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await adminFetch("staff", {
        method: "POST",
        body: {
          email: newEmail.trim(),
          display_name: newName.trim(),
          password: newPassword,
          role_codes: newRoles,
          reason: newReason.trim(),
        },
      });
      setNotice(`Đã cấp tài khoản nhân sự cho ${newEmail.trim()}.`);
      setCreateOpen(false);
      setNewEmail("");
      setNewName("");
      setNewPassword("");
      setNewRoles(["content_editor"]);
      setNewReason("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tạo nhân sự mới.");
    } finally {
      setBusy(false);
    }
  };

  const handleUpdateRoles = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!roleModal) return;
    setBusy(true);
    setError(null);
    try {
      await adminFetch(`staff/${roleModal.id}/roles`, {
        method: "PATCH",
        body: { role_codes: editRoles, reason: editReason.trim() },
      });
      setNotice(`Đã cập nhật vai trò RBAC cho ${roleModal.email}.`);
      setRoleModal(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể cập nhật vai trò nhân sự.");
    } finally {
      setBusy(false);
    }
  };

  const handleToggleStatus = async (row: StaffRow) => {
    const nextStatus = row.status === "active" ? "suspended" : "active";
    setError(null);
    try {
      await adminFetch(`staff/${row.id}/status`, {
        method: "POST",
        body: {
          status: nextStatus,
          reason:
            nextStatus === "suspended"
              ? "Tạm khoá quyền truy cập vận hành từ Operations Studio"
              : "Kích hoạt lại tài khoản nhân sự vận hành",
        },
      });
      setNotice(`Đã chuyển trạng thái ${row.email} sang ${nextStatus}.`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể đổi trạng thái nhân sự.");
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
          <h2 className="ops-card-title">Danh bạ nhân sự vận hành ({items.length})</h2>
          {canManage && (
            <button
              type="button"
              className="ops-btn ops-btn-primary"
              onClick={() => setCreateOpen(true)}
            >
              + Thêm tài khoản nhân sự
            </button>
          )}
        </div>

        <div className="ops-table-wrap">
          <table className="ops-table">
            <thead>
              <tr>
                <th>Nhân sự</th>
                <th>Trạng thái</th>
                <th>Vai trò RBAC</th>
                <th>Số quyền</th>
                <th>Phiên Admin</th>
                <th>Ngày tạo</th>
                <th>Thao tác</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={7}>Đang tải danh sách nhân sự…</td>
                </tr>
              ) : (
                items.map((row) => (
                  <tr key={row.id}>
                    <td>
                      <div style={{ fontWeight: 600 }}>{row.display_name}</div>
                      <div className="ops-mono" style={{ color: "#6f7c77" }}>
                        {row.email}
                      </div>
                    </td>
                    <td>
                      <StatusBadge status={row.status} />
                    </td>
                    <td>
                      <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                        {row.roles.map((r) => (
                          <span key={r} className="ops-role-tag">
                            {ROLE_LABELS[r] ?? r}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td>{row.permissions.length}</td>
                    <td>{row.active_admin_sessions}</td>
                    <td>{formatAdminDate(row.created_at)}</td>
                    <td>
                      {canManage ? (
                        <div className="ops-actions-row">
                          <button
                            type="button"
                            className="ops-btn ops-btn-secondary ops-btn-sm"
                            onClick={() => {
                              setRoleModal(row);
                              setEditRoles(row.roles);
                              setEditReason("");
                            }}
                          >
                            Đổi vai trò
                          </button>
                          <button
                            type="button"
                            className={
                              row.status === "active"
                                ? "ops-btn ops-btn-danger ops-btn-sm"
                                : "ops-btn ops-btn-primary ops-btn-sm"
                            }
                            onClick={() => void handleToggleStatus(row)}
                          >
                            {row.status === "active" ? "Tạm khoá" : "Kích hoạt"}
                          </button>
                        </div>
                      ) : (
                        <span className="ops-kpi-meta">Chỉ xem</span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      <AdminModal open={createOpen} title="Tạo tài khoản nhân sự vận hành" onClose={() => setCreateOpen(false)}>
        <form onSubmit={handleCreate} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div className="ops-field">
            <label className="ops-label" htmlFor="st-email">Email nhân sự</label>
            <input id="st-email" type="email" required className="ops-input" value={newEmail} onChange={(e) => setNewEmail(e.target.value)} />
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="st-name">Tên hiển thị</label>
            <input id="st-name" type="text" required minLength={2} className="ops-input" value={newName} onChange={(e) => setNewName(e.target.value)} />
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="st-pass">Mật khẩu ban đầu (tối thiểu 12 ký tự)</label>
            <input id="st-pass" type="password" required minLength={12} className="ops-input" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} />
          </div>
          <div className="ops-field">
            <span className="ops-label">Vai trò phân công</span>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
              {ALL_ROLE_CODES.map((code) => (
                <label key={code} style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13 }}>
                  <input type="checkbox" checked={newRoles.includes(code)} onChange={() => toggleRole(newRoles, setNewRoles, code)} />
                  <span>{ROLE_LABELS[code] ?? code}</span>
                </label>
              ))}
            </div>
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="st-reason">Lý do cấp tài khoản</label>
            <input id="st-reason" type="text" required minLength={4} className="ops-input" value={newReason} onChange={(e) => setNewReason(e.target.value)} placeholder="Phân công vận hành theo vai trò" />
          </div>
          <div className="ops-actions-row" style={{ justifyContent: "flex-end" }}>
            <button type="button" className="ops-btn ops-btn-secondary" onClick={() => setCreateOpen(false)}>Huỷ</button>
            <button type="submit" disabled={busy || newRoles.length === 0} className="ops-btn ops-btn-primary">
              {busy ? "Đang tạo…" : "Tạo nhân sự"}
            </button>
          </div>
        </form>
      </AdminModal>

      <AdminModal open={roleModal !== null} title="Cập nhật vai trò RBAC" onClose={() => setRoleModal(null)}>
        {roleModal && (
          <form onSubmit={handleUpdateRoles} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <p style={{ margin: 0, fontSize: 13.5 }}>
              Nhân sự: <strong>{roleModal.email}</strong>. Hệ thống bảo vệ không cho phép gỡ quyền
              Super Admin cuối cùng và lập tức vô hiệu hoá token cũ khi hạ quyền.
            </p>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
              {ALL_ROLE_CODES.map((code) => (
                <label key={code} style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13 }}>
                  <input type="checkbox" checked={editRoles.includes(code)} onChange={() => toggleRole(editRoles, setEditRoles, code)} />
                  <span>{ROLE_LABELS[code] ?? code}</span>
                </label>
              ))}
            </div>
            <div className="ops-field">
              <label className="ops-label" htmlFor="edit-role-reason">Lý do điều chỉnh quyền</label>
              <input id="edit-role-reason" type="text" required minLength={4} className="ops-input" value={editReason} onChange={(e) => setEditReason(e.target.value)} />
            </div>
            <div className="ops-actions-row" style={{ justifyContent: "flex-end" }}>
              <button type="button" className="ops-btn ops-btn-secondary" onClick={() => setRoleModal(null)}>Huỷ</button>
              <button type="submit" disabled={busy || editRoles.length === 0} className="ops-btn ops-btn-primary">
                {busy ? "Đang lưu…" : "Lưu thay đổi vai trò"}
              </button>
            </div>
          </form>
        )}
      </AdminModal>
    </>
  );
}

export default function AdminStaffPage() {
  return (
    <AdminShell
      title="Nhân sự vận hành"
      subtitle="Quản lý tài khoản nhân sự, phân công vai trò RBAC theo nguyên tắc đặc quyền tối thiểu và bảo vệ Super Admin cuối cùng."
      requiredPermissions={["staff.read"]}
    >
      <StaffWorkspace />
    </AdminShell>
  );
}
