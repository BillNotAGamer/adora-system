"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AdminShell, StatusBadge, useAdminContext } from "@/components/admin/admin-shell";
import {
  ACTION_LABELS,
  ADMIN_PAGE_TITLES,
  adminFetch,
  clusterLabel,
  hasPermission,
} from "@/lib/admin-client";

interface AccomRow {
  id: string;
  area_key: string;
  revision_no: number;
  destination_cluster: string;
  area_name: string;
  editorial_rationale: string;
  suitable_intents: string[];
  mobility_assumptions: string;
  geographic_reference: string;
  status: string;
}

function AccommodationWorkspace() {
  const { staff } = useAdminContext();
  const canPublish = hasPermission(staff, "knowledge.publish");
  const [items, setItems] = useState<AccomRow[]>([]);
  const [areaKey, setAreaKey] = useState("dalat-tuyen-lam-quiet");
  const [cluster, setCluster] = useState<"dalat" | "hanoi" | "danang-hoian">("dalat");
  const [areaName, setAreaName] = useState("Khu vực Hồ Tuyền Lâm · Rừng thông yên tĩnh");
  const [rationale, setRationale] = useState(
    "Phù hợp khách tìm không gian nghỉ dưỡng tách biệt khỏi khu trung tâm đông đúc, dễ di chuyển xe riêng 15–20 phút vào chợ đêm.",
  );
  const [mobility, setMobility] = useState("Ưu tiên di chuyển bằng xe riêng 4 chỗ hoặc taxi nội vùng.");
  const [geoRef, setGeoRef] = useState("Cụm Nam Đà Lạt · OSM Tuyền Lâm");
  const [provNote, setProvNote] = useState("Gợi ý khu vực biên tập ADORA — không đại diện giá phòng hay đặt phòng thật.");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await adminFetch<{ items: AccomRow[] }>("accommodation/areas");
      setItems(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải danh mục khu vực lưu trú.");
    }
  }, []);

  useEffect(() => {
    const t = window.setTimeout(() => {
      void load();
    }, 0);
    return () => window.clearTimeout(t);
  }, [load]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await adminFetch("accommodation/areas", {
        method: "POST",
        body: {
          area_key: areaKey.trim(),
          destination_cluster: cluster,
          area_name: areaName.trim(),
          editorial_rationale: rationale.trim(),
          suitable_intents: ["nature", "relaxation", "quiet"],
          mobility_assumptions: mobility.trim(),
          geographic_reference: geoRef.trim(),
          provenance_note: provNote.trim(),
        },
      });
      setNotice("Đã tạo bản nháp gợi ý khu vực lưu trú mới.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể lưu khu vực lưu trú.");
    } finally {
      setBusy(false);
    }
  };

  const transition = async (id: string, action: string) => {
    setError(null);
    try {
      await adminFetch(`accommodation/areas/${id}/transition`, {
        method: "POST",
        body: { action, review_notes: `${ACTION_LABELS[action]} khu vực lưu trú` },
      });
      setNotice(`Đã ${ACTION_LABELS[action]?.toLowerCase()} khu vực lưu trú.`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể chuyển trạng thái khu vực lưu trú.");
    }
  };

  return (
    <>
      <div className="ops-banner" data-tone="info">
        <span>Chỉ gợi ý khu vực, không hiển thị tên khách sạn hay giá phòng.</span>
      </div>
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

      <form onSubmit={handleCreate} className="ops-card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <h2 className="ops-card-title">Thêm gợi ý khu vực lưu trú tham chiếu</h2>
        <div className="ops-grid-3">
          <div className="ops-field">
            <label className="ops-label" htmlFor="ac-key">Mã khu vực</label>
            <input id="ac-key" className="ops-input" required value={areaKey} onChange={(e) => setAreaKey(e.target.value)} />
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="ac-cl">Cụm điểm đến</label>
            <select id="ac-cl" className="ops-select" value={cluster} onChange={(e) => setCluster(e.target.value as "dalat" | "hanoi" | "danang-hoian")}>
              <option value="dalat">Đà Lạt</option>
              <option value="hanoi">Hà Nội</option>
              <option value="danang-hoian">Đà Nẵng – Hội An</option>
            </select>
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="ac-geo">Tham chiếu địa lý</label>
            <input id="ac-geo" className="ops-input" required value={geoRef} onChange={(e) => setGeoRef(e.target.value)} />
          </div>
        </div>
        <div className="ops-field">
          <label className="ops-label" htmlFor="ac-name">Tên khu vực gợi ý</label>
          <input id="ac-name" className="ops-input" required value={areaName} onChange={(e) => setAreaName(e.target.value)} />
        </div>
        <div className="ops-field">
          <label className="ops-label" htmlFor="ac-rat">Lý do biên tập &amp; đối tượng phù hợp</label>
          <textarea id="ac-rat" className="ops-textarea" rows={2} required value={rationale} onChange={(e) => setRationale(e.target.value)} />
        </div>
        <div className="ops-grid-2">
          <div className="ops-field">
            <label className="ops-label" htmlFor="ac-mob">Giả định di chuyển nội vùng</label>
            <input id="ac-mob" className="ops-input" required value={mobility} onChange={(e) => setMobility(e.target.value)} />
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="ac-prov">Ghi chú nguồn gốc</label>
            <input id="ac-prov" className="ops-input" required value={provNote} onChange={(e) => setProvNote(e.target.value)} />
          </div>
        </div>
        <div>
          <button type="submit" disabled={busy} className="ops-btn ops-btn-primary">
            {busy ? "Đang lưu…" : "Tạo bản nháp khu vực lưu trú"}
          </button>
        </div>
      </form>

      <div className="ops-card">
        <div className="ops-table-wrap">
          <table className="ops-table">
            <thead>
              <tr>
                <th>Khu vực</th>
                <th>Cụm</th>
                <th>Lý do biên tập</th>
                <th>Trạng thái</th>
                <th>Thao tác</th>
              </tr>
            </thead>
            <tbody>
              {items.length === 0 ? (
                <tr>
                  <td colSpan={5}>Chưa có gợi ý khu vực tùy chỉnh.</td>
                </tr>
              ) : (
                items.map((a) => (
                  <tr key={a.id}>
                    <td>
                      <div style={{ fontWeight: 600 }}>{a.area_name}</div>
                      <div className="ops-mono" style={{ color: "#6f7c77" }}>
                        {a.area_key} · bản {a.revision_no}
                      </div>
                    </td>
                    <td>{clusterLabel(a.destination_cluster)}</td>
                    <td>{a.editorial_rationale}</td>
                    <td>
                      <StatusBadge status={a.status} />
                    </td>
                    <td>
                      <div className="ops-actions-row">
                        {a.status === "draft" && (
                          <button type="button" className="ops-btn ops-btn-secondary ops-btn-sm" onClick={() => void transition(a.id, "submit")}>
                            Gửi duyệt
                          </button>
                        )}
                        {canPublish && a.status === "in_review" && (
                          <button type="button" className="ops-btn ops-btn-primary ops-btn-sm" onClick={() => void transition(a.id, "publish")}>
                            Xuất bản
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

export default function AdminAccommodationPage() {
  return (
    <AdminShell
      title={ADMIN_PAGE_TITLES["/admin/accommodation"]}
      subtitle="Hướng dẫn chọn khu vực ở theo địa lý và nhịp đi. Không hiển thị giá phòng hay tình trạng còn phòng."
      requiredPermissions={["accommodation.manage"]}
    >
      <AccommodationWorkspace />
    </AdminShell>
  );
}
