"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import "./v2-admin.css";
import {
  type AdminStaffIdentity,
  ROLE_LABELS,
  STATUS_TONE_MAP,
  fetchAdminSession,
  hasAnyPermission,
  logoutAdmin,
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
    items: [{ href: "/admin", label: "Operations Overview", requiredPermissions: [] }],
  },
  {
    title: "Người dùng & Phân quyền",
    items: [
      { href: "/admin/customers", label: "Khách hàng", requiredPermissions: ["customers.read"] },
      { href: "/admin/staff", label: "Nhân sự vận hành", requiredPermissions: ["staff.read"] },
      { href: "/admin/roles", label: "Vai trò & Quyền hạn", requiredPermissions: ["staff.read"] },
    ],
  },
  {
    title: "Travel Knowledge CMS",
    items: [
      { href: "/admin/knowledge", label: "Tri thức & Xuất bản", requiredPermissions: ["knowledge.read"] },
      { href: "/admin/content", label: "Nội dung điểm đến", requiredPermissions: ["knowledge.read"] },
      { href: "/admin/media", label: "Media được kiểm duyệt", requiredPermissions: ["media.manage"] },
      { href: "/admin/sources", label: "Nguồn dữ liệu & Quyền", requiredPermissions: ["sources.manage"] },
      { href: "/admin/transport", label: "Di chuyển mô phỏng", requiredPermissions: ["transport.manage"] },
      { href: "/admin/accommodation", label: "Khu vực lưu trú", requiredPermissions: ["accommodation.manage"] },
    ],
  },
  {
    title: "AI & Hành trình",
    items: [
      { href: "/admin/ai", label: "Vận hành AI & Giới hạn", requiredPermissions: ["ai.read"] },
      { href: "/admin/journeys", label: "Hành trình đã lưu", requiredPermissions: ["journeys.read"] },
    ],
  },
  {
    title: "Thương mại & Quản trị",
    items: [
      { href: "/admin/services", label: "Danh mục dịch vụ", requiredPermissions: ["services.manage"] },
      { href: "/admin/orders", label: "Đơn dịch vụ demo", requiredPermissions: ["orders.read"] },
      { href: "/admin/payments", label: "Thanh toán & Đối soát", requiredPermissions: ["payments.read"] },
      { href: "/admin/documents", label: "Hồ sơ Travel Dossier", requiredPermissions: ["documents.read"] },
      { href: "/admin/email", label: "Vận hành Email (Brevo)", requiredPermissions: ["email.read"] },
      { href: "/admin/audit", label: "Nhật ký kiểm toán", requiredPermissions: ["audit.read"] },
      { href: "/admin/settings", label: "Cài đặt hệ thống", requiredPermissions: ["settings.read"] },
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
      {label ?? status}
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
          <p style={{ margin: 0, fontWeight: 600 }}>Đang xác thực phiên Operations Studio…</p>
          <p className="ops-kpi-meta" style={{ marginTop: 6 }}>
            Kiểm tra quyền trực tiếp từ máy chủ ADORA.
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
              <span className="ops-brand-sub">Operations Studio</span>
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
            <div>Phiên quản trị tách biệt · HttpOnly</div>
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
                  Operations Studio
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
                    {ROLE_LABELS[r] ?? r}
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
                  <strong>Không có quyền truy cập khu vực này (403 Forbidden).</strong>
                  <div style={{ marginTop: 4 }}>
                    Vai trò hiện tại ({staff.roles.map((r) => ROLE_LABELS[r] ?? r).join(", ")}) không
                    được cấp quyền: <span className="ops-mono">{requiredPermissions.join(", ")}</span>.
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
