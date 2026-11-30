"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AdminShell, StatusBadge, useAdminContext } from "@/components/admin/admin-shell";
import { adminFetch, formatVnd, hasPermission } from "@/lib/admin-client";

interface TransportRow {
  id: string;
  template_key: string;
  revision_no: number;
  origin_code: string;
  destination_cluster: string;
  mode: string;
  carrier_name: string;
  hub_origin: string;
  hub_destination: string;
  estimated_minutes: number;
  door_to_door_minutes: number;
  illustrative_fare_vnd: number;
  status: string;
}

function TransportWorkspace() {
  const { staff } = useAdminContext();
  const canPublish = hasPermission(staff, "knowledge.publish");
  const [items, setItems] = useState<TransportRow[]>([]);
  const [disclaimer, setDisclaimer] = useState("");
  const [templateKey, setTemplateKey] = useState("sgn-dalat-limousine-vip");
  const [originCode, setOriginCode] = useState<"SGN" | "HAN" | "DAD">("SGN");
  const [cluster, setCluster] = useState<"dalat" | "hanoi" | "danang-hoian">("dalat");
  const [mode, setMode] = useState<"coach" | "flight" | "local">("coach");
  const [carrierName, setCarrierName] = useState("ADORA Highland Limousine");
  const [hubOrigin, setHubOrigin] = useState("Trung tâm TP.HCM");
  const [hubDestination, setHubDestination] = useState("Trung tâm Đà Lạt");
  const [estMin, setEstMin] = useState(360);
  const [d2dMin, setD2dMin] = useState(410);
  const [fare, setFare] = useState(460000);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await adminFetch<{ disclaimer: string; items: TransportRow[] }>("transport/templates");
      setDisclaimer(res.disclaimer);
      setItems(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải mẫu phương tiện mô phỏng.");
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
      await adminFetch("transport/templates", {
        method: "POST",
        body: {
          template_key: templateKey.trim(),
          origin_code: originCode,
          destination_cluster: cluster,
          mode,
          carrier_name: carrierName.trim(),
          hub_origin: hubOrigin.trim(),
          hub_destination: hubDestination.trim(),
          city_pickup_note: "Đón trả mô phỏng theo tuyến biên tập ADORA",
          estimated_minutes: Number(estMin),
          door_to_door_minutes: Number(d2dMin),
          illustrative_fare_vnd: Number(fare),
          transfer_minutes: 30,
          enabled: true,
        },
      });
      setNotice("Đã tạo bản nháp mẫu di chuyển mô phỏng mới.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tạo mẫu di chuyển.");
    } finally {
      setBusy(false);
    }
  };

  const transition = async (id: string, action: string) => {
    setError(null);
    try {
      await adminFetch(`transport/templates/${id}/transition`, {
        method: "POST",
        body: { action, review_notes: `Chuyển trạng thái ${action} cho tuyến mô phỏng` },
      });
      setNotice(`Đã chuyển trạng thái mẫu di chuyển sang ${action}.`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể chuyển trạng thái mẫu di chuyển.");
    }
  };

  return (
    <>
      <div className="ops-banner" data-tone="warn">
        <span>
          <strong>MÔ PHỎNG MINH HOẠ (DEMO):</strong>{" "}
          {disclaimer || "Mọi tuyến và giá vé di chuyển đều là tham chiếu mô phỏng, không phải vé thật."}
        </span>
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
        <h2 className="ops-card-title">Thêm mẫu phương án di chuyển mô phỏng</h2>
        <div className="ops-grid-4">
          <div className="ops-field">
            <label className="ops-label" htmlFor="tr-key">Mã tuyến</label>
            <input id="tr-key" className="ops-input" required value={templateKey} onChange={(e) => setTemplateKey(e.target.value)} />
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="tr-orig">Điểm đi</label>
            <select id="tr-orig" className="ops-select" value={originCode} onChange={(e) => setOriginCode(e.target.value as "SGN" | "HAN" | "DAD")}>
              <option value="SGN">SGN (TP.HCM)</option>
              <option value="HAN">HAN (Hà Nội)</option>
              <option value="DAD">DAD (Đà Nẵng)</option>
            </select>
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="tr-cluster">Cụm điểm đến</label>
            <select id="tr-cluster" className="ops-select" value={cluster} onChange={(e) => setCluster(e.target.value as "dalat" | "hanoi" | "danang-hoian")}>
              <option value="dalat">Đà Lạt</option>
              <option value="hanoi">Hà Nội</option>
              <option value="danang-hoian">Đà Nẵng – Hội An</option>
            </select>
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="tr-mode">Loại hình</label>
            <select id="tr-mode" className="ops-select" value={mode} onChange={(e) => setMode(e.target.value as "coach" | "flight" | "local")}>
              <option value="coach">Xe khách / Limousine</option>
              <option value="flight">Máy bay</option>
              <option value="local">Nội vùng</option>
            </select>
          </div>
        </div>
        <div className="ops-grid-3">
          <div className="ops-field">
            <label className="ops-label" htmlFor="tr-carrier">Tên đơn vị mô phỏng</label>
            <input id="tr-carrier" className="ops-input" required value={carrierName} onChange={(e) => setCarrierName(e.target.value)} />
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="tr-hub-o">Điểm đón tham chiếu</label>
            <input id="tr-hub-o" className="ops-input" required value={hubOrigin} onChange={(e) => setHubOrigin(e.target.value)} />
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="tr-hub-d">Điểm đến tham chiếu</label>
            <input id="tr-hub-d" className="ops-input" required value={hubDestination} onChange={(e) => setHubDestination(e.target.value)} />
          </div>
        </div>
        <div className="ops-grid-3">
          <div className="ops-field">
            <label className="ops-label" htmlFor="tr-est">Thời gian di chuyển (phút)</label>
            <input id="tr-est" type="number" min={15} className="ops-input" value={estMin} onChange={(e) => setEstMin(Number(e.target.value))} />
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="tr-d2d">Tổng door-to-door (phút)</label>
            <input id="tr-d2d" type="number" min={15} className="ops-input" value={d2dMin} onChange={(e) => setD2dMin(Number(e.target.value))} />
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="tr-fare">Giá minh hoạ (VND · mô phỏng)</label>
            <input id="tr-fare" type="number" min={0} className="ops-input" value={fare} onChange={(e) => setFare(Number(e.target.value))} />
          </div>
        </div>
        <div>
          <button type="submit" disabled={busy} className="ops-btn ops-btn-primary">
            {busy ? "Đang lưu…" : "Tạo bản nháp tuyến mô phỏng"}
          </button>
        </div>
      </form>

      <div className="ops-card">
        <div className="ops-table-wrap">
          <table className="ops-table">
            <thead>
              <tr>
                <th>Tuyến &amp; Phiên bản</th>
                <th>Hành trình</th>
                <th>Thời lượng</th>
                <th>Giá minh hoạ</th>
                <th>Trạng thái</th>
                <th>Thao tác</th>
              </tr>
            </thead>
            <tbody>
              {items.length === 0 ? (
                <tr>
                  <td colSpan={6}>Chưa có mẫu di chuyển tuỳ biến nào.</td>
                </tr>
              ) : (
                items.map((t) => (
                  <tr key={t.id}>
                    <td>
                      <div style={{ fontWeight: 600 }}>{t.carrier_name}</div>
                      <div className="ops-mono" style={{ color: "#6f7c77" }}>
                        {t.template_key} · r{t.revision_no} · {t.mode}
                      </div>
                    </td>
                    <td>
                      {t.origin_code} → {t.destination_cluster}
                    </td>
                    <td>
                      {t.estimated_minutes}p (D2D: {t.door_to_door_minutes}p)
                    </td>
                    <td>{formatVnd(t.illustrative_fare_vnd)}</td>
                    <td>
                      <StatusBadge status={t.status} />
                    </td>
                    <td>
                      <div className="ops-actions-row">
                        {t.status === "draft" && (
                          <button type="button" className="ops-btn ops-btn-secondary ops-btn-sm" onClick={() => void transition(t.id, "submit")}>
                            Gửi duyệt
                          </button>
                        )}
                        {canPublish && t.status === "in_review" && (
                          <button type="button" className="ops-btn ops-btn-primary ops-btn-sm" onClick={() => void transition(t.id, "publish")}>
                            Xuất bản Live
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

export default function AdminTransportPage() {
  return (
    <AdminShell
      title="Mẫu di chuyển mô phỏng"
      subtitle="Quản trị mẫu phương tiện tham chiếu cho 3 cụm điểm đến thí điểm; mẫu đã xuất bản được Concierge và Destination Detail sử dụng ngay."
      requiredPermissions={["transport.manage"]}
    >
      <TransportWorkspace />
    </AdminShell>
  );
}
