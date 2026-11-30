"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AdminShell, StatusBadge, useAdminContext } from "@/components/admin/admin-shell";
import {
  adminFetch,
  adminUploadMedia,
  formatAdminDate,
  hasPermission,
} from "@/lib/admin-client";

interface MediaRow {
  id: string;
  target_slug: string;
  mime_type: string;
  byte_size: number;
  sha256: string;
  alt_text: string;
  caption: string;
  source_creator: string;
  license_code: string;
  attribution_text: string;
  allowed_scope: string;
  status: string;
  created_at: string;
}

function MediaWorkspace() {
  const { staff } = useAdminContext();
  const canPublish = hasPermission(staff, "knowledge.publish");
  const [items, setItems] = useState<MediaRow[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [targetSlug, setTargetSlug] = useState("da-lat");
  const [altText, setAltText] = useState("");
  const [caption, setCaption] = useState("");
  const [creator, setCreator] = useState("ADORA Editorial Photography");
  const [licenseCode, setLicenseCode] = useState("CC-BY-4.0");
  const [attribution, setAttribution] = useState("Ảnh tư liệu ADORA · CC-BY-4.0");
  const [allowedScope, setAllowedScope] = useState<"internal_only" | "customer_presentation">("customer_presentation");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await adminFetch<{ items: MediaRow[] }>("media");
      setItems(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải danh mục media.");
    }
  }, []);

  useEffect(() => {
    const t = window.setTimeout(() => {
      void load();
    }, 0);
    return () => window.clearTimeout(t);
  }, [load]);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("target_slug", targetSlug);
      fd.append("alt_text", altText.trim());
      fd.append("caption", caption.trim());
      fd.append("source_creator", creator.trim());
      fd.append("license_code", licenseCode.trim());
      fd.append("attribution_text", attribution.trim());
      fd.append("allowed_scope", allowedScope);
      await adminUploadMedia(fd);
      setNotice("Đã tải lên và kiểm tra chữ ký ảnh thành công (trạng thái Draft).");
      setFile(null);
      setAltText("");
      setCaption("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Tải lên media bị từ chối.");
    } finally {
      setBusy(false);
    }
  };

  const transition = async (id: string, action: string) => {
    setError(null);
    try {
      await adminFetch(`media/${id}/transition`, {
        method: "POST",
        body: { action, review_notes: `Chuyển trạng thái ${action} từ Operations Studio` },
      });
      setNotice(`Đã chuyển trạng thái media sang ${action}.`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể chuyển trạng thái media.");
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

      <form onSubmit={handleUpload} className="ops-card" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <div className="ops-card-header" style={{ marginBottom: 0 }}>
          <h2 className="ops-card-title">Tải lên ảnh được kiểm duyệt (Chỉ WebP / JPEG / PNG · tối đa 5 MB)</h2>
          <span className="ops-kpi-meta">Chặn tự động SVG, HTML, thực thi &amp; lưu ngoài Git</span>
        </div>
        <div className="ops-grid-3">
          <div className="ops-field">
            <label className="ops-label" htmlFor="media-file">Tệp ảnh gốc</label>
            <input
              id="media-file"
              type="file"
              accept="image/webp,image/jpeg,image/png"
              required
              className="ops-input"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="media-slug">Điểm đến áp dụng (slug)</label>
            <select id="media-slug" className="ops-select" value={targetSlug} onChange={(e) => setTargetSlug(e.target.value)}>
              <option value="da-lat">da-lat (Đà Lạt)</option>
              <option value="ha-noi">ha-noi (Hà Nội)</option>
              <option value="da-nang-hoi-an">da-nang-hoi-an (Đà Nẵng – Hội An)</option>
            </select>
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="media-scope">Phạm vi sử dụng</label>
            <select
              id="media-scope"
              className="ops-select"
              value={allowedScope}
              onChange={(e) => setAllowedScope(e.target.value as "internal_only" | "customer_presentation")}
            >
              <option value="customer_presentation">Hiển thị khách hàng (cần duyệt &amp; xuất bản)</option>
              <option value="internal_only">Chỉ dùng nội bộ</option>
            </select>
          </div>
        </div>
        <div className="ops-grid-2">
          <div className="ops-field">
            <label className="ops-label" htmlFor="media-alt">Mô tả thay thế (Alt text)</label>
            <input id="media-alt" type="text" required minLength={3} className="ops-input" value={altText} onChange={(e) => setAltText(e.target.value)} placeholder="Đồi thông sáng sớm tại Đà Lạt" />
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="media-cap">Chú thích hiển thị (Caption)</label>
            <input id="media-cap" type="text" required minLength={3} className="ops-input" value={caption} onChange={(e) => setCaption(e.target.value)} placeholder="Không gian sương sớm tại cụm Đà Lạt" />
          </div>
        </div>
        <div className="ops-grid-3">
          <div className="ops-field">
            <label className="ops-label" htmlFor="media-creator">Tác giả / Nguồn ảnh</label>
            <input id="media-creator" type="text" required className="ops-input" value={creator} onChange={(e) => setCreator(e.target.value)} />
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="media-lic">Mã giấy phép</label>
            <input id="media-lic" type="text" required className="ops-input" value={licenseCode} onChange={(e) => setLicenseCode(e.target.value)} />
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="media-attr">Ghi công bản quyền (Attribution)</label>
            <input id="media-attr" type="text" required className="ops-input" value={attribution} onChange={(e) => setAttribution(e.target.value)} />
          </div>
        </div>
        <div>
          <button type="submit" disabled={busy || !file} className="ops-btn ops-btn-primary">
            {busy ? "Đang xác thực & tải lên…" : "Tải lên kho Media kiểm duyệt"}
          </button>
        </div>
      </form>

      <div className="ops-card">
        <div className="ops-card-header">
          <h2 className="ops-card-title">Danh sách Media ({items.length})</h2>
        </div>
        <div className="ops-table-wrap">
          <table className="ops-table">
            <thead>
              <tr>
                <th>Điểm đến &amp; Định dạng</th>
                <th>Chú thích &amp; Bản quyền</th>
                <th>Phạm vi</th>
                <th>Trạng thái</th>
                <th>Ngày tải</th>
                <th>Thao tác</th>
              </tr>
            </thead>
            <tbody>
              {items.length === 0 ? (
                <tr>
                  <td colSpan={6}>Chưa có tài nguyên media nào được tải lên.</td>
                </tr>
              ) : (
                items.map((m) => (
                  <tr key={m.id}>
                    <td>
                      <div style={{ fontWeight: 600 }}>{m.target_slug}</div>
                      <div className="ops-mono" style={{ color: "#6f7c77" }}>
                        {m.mime_type} · {(m.byte_size / 1024).toFixed(1)} KB
                      </div>
                    </td>
                    <td>
                      <div style={{ fontWeight: 600 }}>{m.caption}</div>
                      <div className="ops-kpi-meta">
                        {m.license_code} · {m.attribution_text}
                      </div>
                    </td>
                    <td>
                      <StatusBadge status={m.allowed_scope === "customer_presentation" ? "info" : "neutral"} label={m.allowed_scope} />
                    </td>
                    <td>
                      <StatusBadge status={m.status} />
                    </td>
                    <td>{formatAdminDate(m.created_at)}</td>
                    <td>
                      <div className="ops-actions-row">
                        {m.status === "draft" && (
                          <button type="button" className="ops-btn ops-btn-secondary ops-btn-sm" onClick={() => void transition(m.id, "submit")}>
                            Gửi duyệt
                          </button>
                        )}
                        {canPublish && m.status === "in_review" && (
                          <button type="button" className="ops-btn ops-btn-primary ops-btn-sm" onClick={() => void transition(m.id, "approve")}>
                            Phê duyệt
                          </button>
                        )}
                        {canPublish && m.status === "approved" && (
                          <button type="button" className="ops-btn ops-btn-primary ops-btn-sm" onClick={() => void transition(m.id, "publish")}>
                            Xuất bản Live
                          </button>
                        )}
                        {canPublish && m.status === "published" && (
                          <button type="button" className="ops-btn ops-btn-secondary ops-btn-sm" onClick={() => void transition(m.id, "archive")}>
                            Lưu trữ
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
    </>
  );
}

export default function AdminMediaPage() {
  return (
    <AdminShell
      title="Media được kiểm duyệt & Bản quyền"
      subtitle="Xác thực chữ ký nhị phân (WebP/JPEG/PNG), kiểm soát giấy phép và chỉ phục vụ ảnh đã xuất bản với phạm vi hiển thị khách hàng."
      requiredPermissions={["media.manage"]}
    >
      <MediaWorkspace />
    </AdminShell>
  );
}
