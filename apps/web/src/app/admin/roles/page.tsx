"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AdminShell, StatusBadge, useAdminContext } from "@/components/admin/admin-shell";
import {
  ADMIN_PAGE_TITLES,
  ROLE_DESCRIPTIONS,
  adminFetch,
  hasPermission,
  permissionLabel,
  roleLabel,
} from "@/lib/admin-client";

interface RoleItem {
  code: string;
  display_name: string;
  description: string;
  is_system: boolean;
  permissions: string[];
  active_members: number;
}

interface RolesPayload {
  all_permissions: string[];
  reserved_super_admin_permissions: string[];
  items: RoleItem[];
}

function RolesWorkspace() {
  const { staff } = useAdminContext();
  const canManage = hasPermission(staff, "roles.manage");

  const [data, setData] = useState<RolesPayload | null>(null);
  const [selectedCode, setSelectedCode] = useState<string | null>(null);
  const [draftPerms, setDraftPerms] = useState<string[]>([]);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setError(null);
    try {
      const res = await adminFetch<RolesPayload>("roles");
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải danh mục vai trò.");
    }
  }, []);

  useEffect(() => {
    const t = window.setTimeout(() => {
      void load();
    }, 0);
    return () => window.clearTimeout(t);
  }, [load]);

  const startEdit = (role: RoleItem) => {
    setSelectedCode(role.code);
    setDraftPerms([...role.permissions]);
    setReason("");
    setNotice(null);
    setError(null);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedCode) return;
    setBusy(true);
    setError(null);
    try {
      await adminFetch(`roles/${selectedCode}`, {
        method: "PATCH",
        body: { permissions: draftPerms, reason: reason.trim() },
      });
      setNotice(`Đã cập nhật quyền cho vai trò ${roleLabel(selectedCode)}.`);
      setSelectedCode(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể lưu quyền của vai trò.");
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

      {data && (
        <p className="ops-kpi-meta" style={{ margin: 0 }}>
          {data.all_permissions.length} quyền · {data.items.length} vai trò
        </p>
      )}

      {data && (
        <div className="ops-grid-2">
          {data.items.map((role) => {
            const locked = role.code === "super_admin";
            return (
              <div key={role.code} className="ops-card">
                <div className="ops-card-header">
                  <div>
                    <h2 className="ops-card-title">{roleLabel(role.code, role.display_name)}</h2>
                    <span className="ops-mono" style={{ color: "#6f7c77" }}>
                      {role.active_members} nhân sự đang hoạt động
                    </span>
                  </div>
                  <div className="ops-actions-row">
                    <StatusBadge
                      status={locked ? "info" : "active"}
                      label={locked ? "Khóa bảo vệ" : `${role.permissions.length} quyền`}
                    />
                    {canManage && !locked && (
                      <button
                        type="button"
                        className="ops-btn ops-btn-secondary ops-btn-sm"
                        onClick={() => startEdit(role)}
                      >
                        Chỉnh quyền
                      </button>
                    )}
                  </div>
                </div>
                <p style={{ margin: "0 0 12px", fontSize: 13.5, color: "#4c5a55" }}>
                  {ROLE_DESCRIPTIONS[role.code] ?? role.description}
                </p>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                  {role.permissions.map((p) => (
                    <span key={p} className="ops-badge" data-tone="neutral">
                      {permissionLabel(p)}
                    </span>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {data && selectedCode && (
        <form onSubmit={handleSave} className="ops-card" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div className="ops-card-header" style={{ marginBottom: 0 }}>
            <h2 className="ops-card-title">Chỉnh quyền: {roleLabel(selectedCode)}</h2>
            <button type="button" className="ops-btn ops-btn-secondary ops-btn-sm" onClick={() => setSelectedCode(null)}>
              Hủy
            </button>
          </div>
          <p className="ops-kpi-meta" style={{ margin: 0 }}>
            Các quyền nhạy cảm ({data.reserved_super_admin_permissions.map(permissionLabel).join(", ")}) chỉ dành cho{" "}
            {roleLabel("super_admin")}.
          </p>
          <div className="ops-grid-3">
            {data.all_permissions.map((perm) => {
              const reserved = data.reserved_super_admin_permissions.includes(perm);
              return (
                <label key={perm} style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13, opacity: reserved ? 0.5 : 1 }}>
                  <input
                    type="checkbox"
                    disabled={reserved}
                    checked={draftPerms.includes(perm)}
                    onChange={() =>
                      setDraftPerms((prev) =>
                        prev.includes(perm) ? prev.filter((x) => x !== perm) : [...prev, perm],
                      )
                    }
                  />
                  <span>{permissionLabel(perm)}</span>
                </label>
              );
            })}
          </div>
          <div className="ops-field" style={{ maxWidth: 480 }}>
            <label className="ops-label" htmlFor="role-edit-reason">Lý do cập nhật quyền</label>
            <input
              id="role-edit-reason"
              type="text"
              required
              minLength={4}
              className="ops-input"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          </div>
          <div>
            <button type="submit" disabled={busy || draftPerms.length === 0} className="ops-btn ops-btn-primary">
              {busy ? "Đang lưu…" : "Lưu vai trò"}
            </button>
          </div>
        </form>
      )}
    </>
  );
}

export default function AdminRolesPage() {
  return (
    <AdminShell
      title={ADMIN_PAGE_TITLES["/admin/roles"]}
      subtitle="Phân quyền theo vai trò. Quyền cấp hệ thống chỉ dành cho Quản trị cấp cao."
      requiredPermissions={["staff.read"]}
    >
      <RolesWorkspace />
    </AdminShell>
  );
}
