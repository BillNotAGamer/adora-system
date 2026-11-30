"use client";

import React, { Suspense, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import "@/components/admin/v2-admin.css";
import { AdminApiError, loginAdmin } from "@/lib/admin-client";

function AdminLoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const nextPath = searchParams.get("next") || "/admin";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await loginAdmin(email.trim(), password);
      const safeNext = nextPath.startsWith("/admin") && !nextPath.startsWith("/admin/login") ? nextPath : "/admin";
      router.replace(safeNext);
    } catch (err) {
      if (err instanceof AdminApiError) {
        setError(err.message);
      } else {
        setError("Không thể đăng nhập quản trị. Vui lòng kiểm tra thông tin.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="ops-login-shell">
      <div className="ops-login-card">
        <div>
          <div style={{ fontSize: 11, fontWeight: 700, letterSpacing: "0.14em", color: "#a67c46", textTransform: "uppercase" }}>
            ADORA Administration &amp; Operations
          </div>
          <h1 style={{ margin: "6px 0 6px", fontSize: 24, fontWeight: 700, color: "#132822" }}>
            Đăng nhập Operations Studio
          </h1>
          <p style={{ margin: 0, fontSize: 13.5, color: "#4c5a55", lineHeight: 1.5 }}>
            Cổng quản trị dành riêng cho nhân sự vận hành được phân quyền RBAC. Phiên đăng nhập quản trị
            hoàn toàn tách biệt với tài khoản khách hàng.
          </p>
        </div>

        {error && (
          <div className="ops-banner" data-tone="danger" role="alert">
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div className="ops-field">
            <label htmlFor="admin-email" className="ops-label">
              Email nhân sự
            </label>
            <input
              id="admin-email"
              name="email"
              type="email"
              required
              autoComplete="username"
              className="ops-input"
              placeholder="staff@adora.example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>

          <div className="ops-field">
            <label htmlFor="admin-password" className="ops-label">
              Mật khẩu quản trị
            </label>
            <input
              id="admin-password"
              name="password"
              type="password"
              required
              autoComplete="current-password"
              className="ops-input"
              placeholder="Nhập mật khẩu đã cấp"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="ops-btn ops-btn-primary"
            style={{ width: "100%", padding: "11px 16px", marginTop: 4 }}
          >
            {submitting ? "Đang xác thực quyền…" : "Đăng nhập Operations Studio"}
          </button>
        </form>

        <div
          style={{
            borderTop: "1px solid #e3ded4",
            paddingTop: 14,
            fontSize: 12.5,
            color: "#6f7c77",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 10,
            flexWrap: "wrap",
          }}
        >
          <span>Mọi phiên quản trị đều được ghi nhận kiểm toán.</span>
          <Link href="/" style={{ color: "#18352c", fontWeight: 600, textDecoration: "none" }}>
            Về trang chủ ADORA
          </Link>
        </div>
      </div>
    </div>
  );
}

export default function AdminLoginPage() {
  return (
    <Suspense fallback={<div className="ops-login-shell" />}>
      <AdminLoginForm />
    </Suspense>
  );
}
