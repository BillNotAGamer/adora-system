"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AdminShell, StatusBadge, useAdminContext } from "@/components/admin/admin-shell";
import { adminFetch, hasPermission } from "@/lib/admin-client";

interface ClusterCatalog {
  source_entry_id: string;
  cluster: string;
  display_name: string;
  tagline: string;
  story: string;
}

function ContentWorkbench() {
  const { staff } = useAdminContext();
  const canEdit = hasPermission(staff, "knowledge.edit");
  const [clusters, setClusters] = useState<ClusterCatalog[]>([]);
  const [selected, setSelected] = useState<string>("cluster:dalat");
  const [displayName, setDisplayName] = useState("");
  const [tagline, setTagline] = useState("");
  const [story, setStory] = useState("");
  const [summary, setSummary] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await adminFetch<{
        featured_clusters?: Array<{
          cluster: string;
          name: string;
          tagline: string;
          story: string;
        }>;
      }>("knowledge/catalog");
      const mapped: ClusterCatalog[] = (res.featured_clusters ?? []).map((c) => ({
        source_entry_id: `cluster:${c.cluster}`,
        cluster: c.cluster,
        display_name: c.name,
        tagline: c.tagline,
        story: c.story,
      }));
      setClusters(mapped);
      const first = mapped.find((c) => c.source_entry_id === selected) ?? mapped[0];
      if (first) {
        setSelected(first.source_entry_id);
        setDisplayName(first.display_name);
        setTagline(first.tagline);
        setStory(first.story);
        setSummary(first.tagline);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải danh mục biên tập.");
    }
  }, [selected]);

  useEffect(() => {
    const t = window.setTimeout(() => {
      void load();
    }, 0);
    return () => window.clearTimeout(t);
  }, [load]);

  const selectCluster = (c: ClusterCatalog) => {
    setSelected(c.source_entry_id);
    setDisplayName(c.display_name);
    setTagline(c.tagline);
    setStory(c.story);
    setSummary(c.tagline);
    setNotice(null);
    setError(null);
  };

  const handleSaveDraft = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await adminFetch("knowledge/entries", {
        method: "POST",
        body: {
          source_entry_id: selected,
          entity_scope: "pilot_cluster",
          display_name: displayName.trim(),
          editorial_summary: summary.trim(),
          tagline: tagline.trim(),
          story: story.trim(),
          intent_tags: ["nature", "culture", "relaxation"],
          editorial_weight: 20,
          reference_kind: "cluster",
          source_provenance: { source_name: "ADORA Editorial Curation", license_code: "ADORA-EDITORIAL" },
        },
      });
      setNotice("Đã lưu bản nháp câu chuyện điểm đến. Chuyển sang Tri thức & Xuất bản để gửi duyệt và xuất bản.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể lưu bản nháp nội dung.");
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
          <Link href="/admin/knowledge" className="ops-btn ops-btn-primary ops-btn-sm">
            Mở hàng đợi xuất bản →
          </Link>
        </div>
      )}

      <div className="ops-grid-3">
        {clusters.map((c) => (
          <button
            key={c.source_entry_id}
            type="button"
            onClick={() => selectCluster(c)}
            className="ops-card"
            style={{
              textAlign: "left",
              cursor: "pointer",
              borderColor: selected === c.source_entry_id ? "#18352c" : undefined,
              borderWidth: selected === c.source_entry_id ? 2 : 1,
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <strong>{c.display_name}</strong>
              <StatusBadge status="active" label={c.cluster} />
            </div>
            <p className="ops-kpi-meta" style={{ marginTop: 8, marginBottom: 0 }}>
              {c.tagline}
            </p>
          </button>
        ))}
      </div>

      <form onSubmit={handleSaveDraft} className="ops-card" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <div className="ops-card-header" style={{ marginBottom: 0 }}>
          <h2 className="ops-card-title">Soạn thảo nội dung biên tập: {selected}</h2>
          <Link
            href={`/destinations/${
              selected === "cluster:dalat"
                ? "da-lat"
                : selected === "cluster:hanoi"
                  ? "ha-noi"
                  : "da-nang-hoi-an"
            }`}
            className="ops-btn ops-btn-secondary ops-btn-sm"
          >
            Xem trang khách hàng hiện tại ↗
          </Link>
        </div>
        <div className="ops-grid-2">
          <div className="ops-field">
            <label className="ops-label" htmlFor="ct-name">Tiêu đề hiển thị</label>
            <input id="ct-name" className="ops-input" required value={displayName} onChange={(e) => setDisplayName(e.target.value)} disabled={!canEdit} />
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="ct-tagline">Tagline điểm đến</label>
            <input id="ct-tagline" className="ops-input" required value={tagline} onChange={(e) => setTagline(e.target.value)} disabled={!canEdit} />
          </div>
        </div>
        <div className="ops-field">
          <label className="ops-label" htmlFor="ct-summary">Tóm tắt khám phá</label>
          <textarea id="ct-summary" className="ops-textarea" rows={2} required value={summary} onChange={(e) => setSummary(e.target.value)} disabled={!canEdit} />
        </div>
        <div className="ops-field">
          <label className="ops-label" htmlFor="ct-story">Câu chuyện biên tập chi tiết</label>
          <textarea id="ct-story" className="ops-textarea" rows={4} required value={story} onChange={(e) => setStory(e.target.value)} disabled={!canEdit} />
        </div>
        {canEdit && (
          <div>
            <button type="submit" disabled={busy} className="ops-btn ops-btn-primary">
              {busy ? "Đang lưu bản nháp…" : "Tạo bản nháp biên tập (Draft)"}
            </button>
          </div>
        )}
      </form>
    </>
  );
}

export default function AdminContentPage() {
  return (
    <AdminShell
      title="Nội dung & Câu chuyện điểm đến"
      subtitle="Không gian biên tập tập trung cho 3 cụm điểm đến cốt lõi của ADORA. Mọi chỉnh sửa đều đi qua quy trình Draft → Review → Publish."
      requiredPermissions={["knowledge.read"]}
    >
      <ContentWorkbench />
    </AdminShell>
  );
}
