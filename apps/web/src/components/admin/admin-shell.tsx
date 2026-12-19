"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import "./v2-admin.css";
import {
  type AdminStaffIdentity,
  ADMIN_PAGE_TITLES,
  STATUS_TONE_MAP,
  fetchAdminSession,
  hasAnyPermission,
  logoutAdmin,
  permissionLabel,
  roleLabel,
  statusLabel,
} from "@/lib/admin-client";

interface NavItem {
  href: string;
  label: string;
  requiredPermissions: string[];
}

interface NavGroup {
  title: string;
  items: NavItem[];
}

const NAV_GROUPS: NavGroup[] = [
  {
    title: "Tổng quan",
    items: [{ href: "/admin", label: ADMIN_PAGE_TITLES["/admin"], requiredPermissions: [] }],
  },
  {
    title: "Người dùng & Phân quyền",
    items: [
      { href: "/admin/customers", label: ADMIN_PAGE_TITLES["/admin/customers"], requiredPermissions: ["customers.read"] },
      { href: "/admin/staff", label: ADMIN_PAGE_TITLES["/admin/staff"], requiredPermissions: ["staff.read"] },
      { href: "/admin/roles", label: ADMIN_PAGE_TITLES["/admin/roles"], requiredPermissions: ["staff.read"] },
    ],
  },
  {
    title: "Nội dung du lịch",
    items: [
      { href: "/admin/knowledge", label: ADMIN_PAGE_TITLES["/admin/knowledge"], requiredPermissions: ["knowledge.read"] },
      { href: "/admin/content", label: ADMIN_PAGE_TITLES["/admin/content"], requiredPermissions: ["knowledge.read"] },
      { href: "/admin/media", label: ADMIN_PAGE_TITLES["/admin/media"], requiredPermissions: ["media.manage"] },
      { href: "/admin/sources", label: ADMIN_PAGE_TITLES["/admin/sources"], requiredPermissions: ["sources.manage"] },
      { href: "/admin/transport", label: ADMIN_PAGE_TITLES["/admin/transport"], requiredPermissions: ["transport.manage"] },
      { href: "/admin/accommodation", label: ADMIN_PAGE_TITLES["/admin/accommodation"], requiredPermissions: ["accommodation.manage"] },
    ],
  },
  {
    title: "AI & Hành trình",
    items: [
      { href: "/admin/ai", label: ADMIN_PAGE_TITLES["/admin/ai"], requiredPermissions: ["ai.read"] },
      { href: "/admin/journeys", label: ADMIN_PAGE_TITLES["/admin/journeys"], requiredPermissions: ["journeys.read"] },
    ],
  },
  {
    title: "Bán hàng & Hệ thống",
    items: [
      { href: "/admin/services", label: ADMIN_PAGE_TITLES["/admin/services"], requiredPermissions: ["services.manage"] },
      { href: "/admin/orders", label: ADMIN_PAGE_TITLES["/admin/orders"], requiredPermissions: ["orders.read"] },
      { href: "/admin/payments", label: ADMIN_PAGE_TITLES["/admin/payments"], requiredPermissions: ["payments.read"] },
      { href: "/admin/documents", label: ADMIN_PAGE_TITLES["/admin/documents"], requiredPermissions: ["documents.read"] },
      { href: "/admin/email", label: ADMIN_PAGE_TITLES["/admin/email"], requiredPermissions: ["email.read"] },
      { href: "/admin/audit", label: ADMIN_PAGE_TITLES["/admin/audit"], requiredPermissions: ["audit.read"] },
      { href: "/admin/settings", label: ADMIN_PAGE_TITLES["/admin/settings"], requiredPermissions: ["settings.read"] },
    ],
  },
];

interface AdminContextValue {
  staff: AdminStaffIdentity | null;
  loading: boolean;
  refreshSession: () => Promise<void>;
}

const AdminContext = createContext<AdminContextValue>({
  staff: null,
  loading: true,
  refreshSession: async () => undefined,
});

export function useAdminContext() {
  return useContext(AdminContext);
}

export function StatusBadge({ status, label }: { status: string; label?: string }) {
  const tone = STATUS_TONE_MAP[status] ?? "neutral";
  return (
    <span className="ops-badge" data-tone={tone}>
      {label ?? statusLabel(status)}
    </span>
  );
}

export function AdminModal({
  open,
  title,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: React.ReactNode;
}) {
  if (!open) return null;
  return (
    <div
      className="ops-modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label={title}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="ops-modal">
        <div className="ops-card-header" style={{ marginBottom: 0 }}>
          <h2 className="ops-card-title" style={{ fontSize: 18 }}>
            {title}
          </h2>
          <button type="button" className="ops-btn ops-btn-secondary ops-btn-sm" onClick={onClose}>
            Đóng
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function AdminShell({
  title,
  subtitle,
  requiredPermissions = [],
  actions,
  children,
}: {
  title: string;
  subtitle?: string;
  requiredPermissions?: string[];
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const [staff, setStaff] = useState<AdminStaffIdentity | null>(null);
  const [loading, setLoading] = useState(true);
  const [drawerOpen, setDrawerOpen] = useState(false);

  const refreshSession = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetchAdminSession();
      if (!res.authenticated || !res.staff) {
        setStaff(null);
        router.replace(`/admin/login?next=${encodeURIComponent(pathname || "/admin")}`);
      } else {
        setStaff(res.staff);
      }
    } finally {
      setLoading(false);
    }
  }, [pathname, router]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void refreshSession();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [refreshSession]);

  const handleLogout = async () => {
    await logoutAdmin();
    router.replace("/admin/login");
  };

  if (loading) {
    return (
      <div className="ops-root" style={{ alignItems: "center", justifyContent: "center" }}>
        <div className="ops-card" style={{ maxWidth: 400, textAlign: "center" }}>
          <p style={{ margin: 0, fontWeight: 600 }}>Đang xác thực phiên quản trị…</p>
          <p className="ops-kpi-meta" style={{ marginTop: 6 }}>
            Đang kiểm tra quyền truy cập.
          </p>
        </div>
      </div>
    );
  }

  if (!staff) return null;

  const authorized = hasAnyPermission(staff, requiredPermissions);

  return (
    <AdminContext.Provider value={{ staff, loading, refreshSession }}>
      <div className="ops-root">
        {drawerOpen && (
          <div className="ops-drawer-backdrop" onClick={() => setDrawerOpen(false)} />
        )}
        <aside className="ops-rail" data-open={drawerOpen ? "true" : "false"} aria-label="Điều hướng quản trị">
          <div className="ops-brand">
            <Link href="/admin" className="ops-brand-mark" onClick={() => setDrawerOpen(false)}>
              <span className="ops-brand-title">ADORA</span>
              <span className="ops-brand-sub">Trang quản trị</span>
            </Link>
          </div>
          <nav className="ops-nav">
            {NAV_GROUPS.map((group) => {
              const visibleItems = group.items.filter((item) =>
                hasAnyPermission(staff, item.requiredPermissions),
              );
              if (visibleItems.length === 0) return null;
              return (
                <div key={group.title}>
                  <div className="ops-nav-group-label">{group.title}</div>
                  <ul className="ops-nav-list">
                    {visibleItems.map((item) => {
                      const active = pathname === item.href;
                      return (
                        <li key={item.href}>
                          <Link
                            href={item.href}
                            className="ops-nav-link"
                            data-active={active ? "true" : "false"}
                            onClick={() => setDrawerOpen(false)}
                          >
                            <span>{item.label}</span>
                          </Link>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              );
            })}
          </nav>
          <div className="ops-rail-footer">
            <div>Phiên quản trị riêng biệt</div>
            <Link
              href="/destinations"
              style={{ color: "#e9d4b0", textDecoration: "none", fontWeight: 500 }}
            >
              Mở trang khách hàng ↗
            </Link>
          </div>
        </aside>

        <div className="ops-main-col">
          <header className="ops-topbar">
            <div className="ops-topbar-left">
              <button
                type="button"
                className="ops-menu-btn"
                aria-label="Mở menu điều hướng"
                onClick={() => setDrawerOpen((prev) => !prev)}
              >
                ☰
              </button>
              <div className="ops-breadcrumb">
                <Link href="/admin" style={{ color: "inherit", textDecoration: "none" }}>
                  Quản trị
                </Link>
                <span>/</span>
                <strong>{title}</strong>
              </div>
            </div>
            <div className="ops-topbar-right">
              <div className="ops-staff-chip" data-testid="admin-staff-chip">
                <span>{staff.display_name}</span>
                {staff.roles.map((r) => (
                  <span key={r} className="ops-role-tag">
                    {roleLabel(r)}
                  </span>
                ))}
              </div>
              <button
                type="button"
                className="ops-btn ops-btn-secondary ops-btn-sm"
                onClick={handleLogout}
              >
                Đăng xuất
              </button>
            </div>
          </header>

          <main className="ops-content">
            <div className="ops-page-header">
              <div>
                <h1 className="ops-page-title">{title}</h1>
                {subtitle && <p className="ops-page-subtitle">{subtitle}</p>}
              </div>
              {actions && <div className="ops-actions-row">{actions}</div>}
            </div>

            {!authorized ? (
              <div className="ops-banner" data-tone="danger" role="alert">
                <div>
                  <strong>Bạn không có quyền truy cập trang này.</strong>
                  <div style={{ marginTop: 4 }}>
                    Vai trò hiện tại ({staff.roles.map((r) => roleLabel(r)).join(", ")}) cần thêm quyền:{" "}
                    {requiredPermissions.map((key) => permissionLabel(key)).join(", ")}.
                  </div>
                </div>
                <Link href="/admin" className="ops-btn ops-btn-secondary ops-btn-sm">
                  Quay về tổng quan
                </Link>
              </div>
            ) : (
              children
            )}
          </main>
        </div>
      </div>
    </AdminContext.Provider>
  );
}
