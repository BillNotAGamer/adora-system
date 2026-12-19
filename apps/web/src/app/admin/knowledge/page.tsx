"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AdminModal,
  AdminShell,
  StatusBadge,
  useAdminContext,
} from "@/components/admin/admin-shell";
import {
  ADMIN_PAGE_TITLES,
  adminFetch,
  clusterLabel,
  formatAdminDate,
  hasPermission,
} from "@/lib/admin-client";

interface BaselineCluster {
  source_entry_id: string;
  cluster: string;
  display_name: string;
  tagline: string;
  story: string;
  planning_eligible: boolean;
}

interface BaselineEntry {
  source_entry_id: string;
  name: string;
  province_code: string;
  province_name: string;
  cluster: string;
  planning_eligible: boolean;
  intent_tags: string[];
}

interface PilotPlaceEntry {
  id: string;
  name: string;
  source_name: string;
  cluster: string;
  area: string;
  taxonomy: string;
  quality: string;
  cms_overlaid: boolean;
}

interface ProvinceSummary {
  code: string;
  name: string;
  entry_count?: number;
}

interface CoverageSummary {
  province_count: number;
  national_discovery_total: number;
  settlement_anchor_count: number;
  attraction_reference_count: number;
  pilot_cluster_count: number;
  pilot_eligible_activity_total: number;
  active_publication_version: number | null;
}

interface EditorialRevision {
  id: string;
  source_entry_id: string;
  entity_scope: string;
  revision_no: number;
  status: string;
  display_name: string;
  editorial_summary: string;
  tagline: string | null;
  story: string | null;
  intent_tags: string[];
  editorial_weight: number;
  author_id: string;
  reviewer_id: string | null;
  review_notes: string | null;
  updated_at: string;
}

interface PublicationRow {
  id: string;
  version_no: number;
  status: string;
  change_summary: string;
  snapshot_sha256: string;
  entry_count: number;
  rollback_from_version: number | null;
  published_at: string;
}

const SCOPE_LABELS: Record<string, string> = {
  pilot_cluster: "Cụm thí điểm",
  discovery_entry: "Điểm đến",
  poi: "Địa điểm",
};

const TAXONOMY_LABELS: Record<string, string> = {
  museum: "Bảo tàng",
  history_museum: "Bảo tàng lịch sử",
  historic_site: "Di tích",
  monument: "Đài tưởng niệm",
  viewpoint: "Điểm ngắm cảnh",
  park: "Công viên",
  beach: "Bãi biển",
  zoo: "Vườn thú",
  theme_park: "Công viên chủ đề",
  amusement_park: "Khu vui chơi",
};

/** Cluster entries show their name; other entries keep their reference code. */
function entryLabel(sourceEntryId: string): string {
  return sourceEntryId.startsWith("cluster:") ? clusterLabel(sourceEntryId) : sourceEntryId;
}

function KnowledgeCmsWorkspace() {
  const { staff } = useAdminContext();
  const canEdit = hasPermission(staff, "knowledge.edit");
  const canPublish = hasPermission(staff, "knowledge.publish");

  const [tab, setTab] = useState<"revisions" | "catalog" | "pilot" | "publications">("revisions");
  const [clusters, setClusters] = useState<BaselineCluster[]>([]);
  const [baselineEntries, setBaselineEntries] = useState<BaselineEntry[]>([]);
  const [baselineTotal, setBaselineTotal] = useState(0);
  const [catalogOffset, setCatalogOffset] = useState(0);
  const [provinceFilter, setProvinceFilter] = useState("");
  const [provinces, setProvinces] = useState<ProvinceSummary[]>([]);
  const [coverage, setCoverage] = useState<CoverageSummary | null>(null);
  const [pilotPlaces, setPilotPlaces] = useState<PilotPlaceEntry[]>([]);
  const [pilotTotal, setPilotTotal] = useState(0);
  const [pilotCluster, setPilotCluster] = useState<"all" | "hanoi" | "dalat" | "danang-hoian">("all");
  const [pilotSearchQ, setPilotSearchQ] = useState("");
  const [pilotOffset, setPilotOffset] = useState(0);
  const [revisions, setRevisions] = useState<EditorialRevision[]>([]);
  const [publications, setPublications] = useState<PublicationRow[]>([]);
  const [searchQ, setSearchQ] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [draftOpen, setDraftOpen] = useState(false);
  const [scope, setScope] = useState<"pilot_cluster" | "discovery_entry" | "poi">("pilot_cluster");
  const [sourceEntryId, setSourceEntryId] = useState("cluster:dalat");
  const [displayName, setDisplayName] = useState("");
  const [summary, setSummary] = useState("");
  const [tagline, setTagline] = useState("");
  const [story, setStory] = useState("");
  const [intentsText, setIntentsText] = useState("nature, relaxation");
  const [weight, setWeight] = useState(10);

  const [reviewTarget, setReviewTarget] = useState<EditorialRevision | null>(null);
  const [reviewDecision, setReviewDecision] = useState<"approve" | "reject">("approve");
  const [reviewNotes, setReviewNotes] = useState("");

  const [publishSummary, setPublishSummary] = useState("");
  const [busy, setBusy] = useState(false);

  const loadAll = useCallback(async () => {
    setError(null);
    try {
      const [cov, cat, pilot, revs, pubs] = await Promise.all([
        adminFetch<CoverageSummary>("knowledge/coverage"),
        adminFetch<{
          featured_clusters?: Array<{
            cluster: string;
            slug: string;
            name: string;
            tagline: string;
            story: string;
            planning_eligible: boolean;
          }>;
          provinces?: ProvinceSummary[];
          total?: number;
          items?: Array<{
            id: string;
            display_name?: string;
            source_name?: string;
            province_code: string;
            province_name: string;
            cluster: string;
            planning_eligible: boolean;
            intents?: string[];
          }>;
        }>("knowledge/catalog", {
          query: {
            q: searchQ.trim() || undefined,
            province_code: provinceFilter || undefined,
            limit: 50,
            offset: catalogOffset,
          },
        }),
        adminFetch<{
          items?: PilotPlaceEntry[];
          total?: number;
        }>("knowledge/pilot-places", {
          query: {
            cluster: pilotCluster,
            q: pilotSearchQ.trim() || undefined,
            limit: 40,
            offset: pilotOffset,
          },
        }),
        adminFetch<{ items?: EditorialRevision[] }>("knowledge/entries"),
        adminFetch<{ items?: PublicationRow[] }>("knowledge/publications"),
      ]);
      setCoverage(cov);
      setProvinces(cat.provinces ?? []);
      setBaselineTotal(cat.total ?? 0);
      setClusters(
        (cat.featured_clusters ?? []).map((c) => ({
          source_entry_id: `cluster:${c.cluster}`,
          cluster: c.cluster,
          display_name: c.name,
          tagline: c.tagline,
          story: c.story,
          planning_eligible: Boolean(c.planning_eligible),
        })),
      );
      setBaselineEntries(
        (cat.items ?? []).map((e) => ({
          source_entry_id: e.id,
          name: e.display_name || e.source_name || e.id,
          province_code: e.province_code,
          province_name: e.province_name,
          cluster: e.cluster,
          planning_eligible: Boolean(e.planning_eligible),
          intent_tags: e.intents ?? [],
        })),
      );
      setPilotPlaces(pilot.items ?? []);
      setPilotTotal(pilot.total ?? 0);
      setRevisions(revs.items ?? []);
      setPublications(pubs.items ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải kho tri thức.");
    }
  }, [searchQ, provinceFilter, catalogOffset, pilotCluster, pilotSearchQ, pilotOffset]);

  useEffect(() => {
    const t = window.setTimeout(() => {
      void loadAll();
    }, 0);
    return () => window.clearTimeout(t);
  }, [loadAll]);

  const openDraftFor = (
    nextScope: "pilot_cluster" | "discovery_entry" | "poi",
    srcId: string,
    name: string,
    defaultSummary: string,
    defaultTagline?: string,
    defaultStory?: string,
  ) => {
    setScope(nextScope);
    setSourceEntryId(srcId);
    setDisplayName(name);
    setSummary(defaultSummary);
    setTagline(defaultTagline ?? "");
    setStory(defaultStory ?? "");
    setDraftOpen(true);
  };

  const handleCreateDraft = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const intent_tags = intentsText
        .split(",")
        .map((s) => s.trim().toLowerCase())
        .filter(Boolean);
      await adminFetch("knowledge/entries", {
        method: "POST",
        body: {
          source_entry_id: sourceEntryId.trim(),
          entity_scope: scope,
          display_name: displayName.trim(),
          editorial_summary: summary.trim(),
          tagline: tagline.trim() || null,
          story: story.trim() || null,
          intent_tags,
          editorial_weight: Number(weight),
          reference_kind: scope === "pilot_cluster" ? "cluster" : "attraction",
          source_provenance:
            scope === "poi"
              ? { source_name: "ADORA Editorial Verification", license_code: "ADORA-EDITORIAL-INTERNAL" }
              : { source_name: "Baseline Reference Overlay", license_code: "ODbL-1.0" },
        },
      });
      setNotice(`Đã tạo bản nháp mới cho ${entryLabel(sourceEntryId)}.`);
      setDraftOpen(false);
      setTab("revisions");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tạo bản nháp.");
    } finally {
      setBusy(false);
    }
  };

  const handleSubmitForReview = async (id: string) => {
    setError(null);
    try {
      await adminFetch(`knowledge/entries/${id}/submit`, { method: "POST" });
      setNotice("Đã gửi bản nháp vào hàng chờ duyệt.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể gửi kiểm duyệt.");
    }
  };

  const handleReviewSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!reviewTarget) return;
    setBusy(true);
    setError(null);
    try {
      await adminFetch(`knowledge/entries/${reviewTarget.id}/review`, {
        method: "POST",
        body: { decision: reviewDecision, review_notes: reviewNotes.trim() },
      });
      setNotice(
        reviewDecision === "approve"
          ? `Đã phê duyệt bản ghi ${reviewTarget.display_name}.`
          : `Đã từ chối bản ghi ${reviewTarget.display_name}.`,
      );
      setReviewTarget(null);
      setReviewNotes("");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể hoàn tất duyệt bản ghi.");
    } finally {
      setBusy(false);
    }
  };

  const handlePublishBatch = async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await adminFetch<{ version_no: number; entry_count: number }>(
        "knowledge/publications",
        {
          method: "POST",
          body: {
            change_summary:
              publishSummary.trim() ||
              "Xuất bản nội dung đã duyệt cho khách hàng",
          },
        },
      );
      setPublishSummary("");
      await loadAll();
      setTab("publications");
      setNotice(
        `Đã xuất bản phiên bản v${res.version_no} (${res.entry_count} bản ghi) cho khách hàng.`,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể xuất bản nội dung.");
    } finally {
      setBusy(false);
    }
  };

  const handleRollback = async (versionNo: number) => {
    setBusy(true);
    setError(null);
    try {
      const res = await adminFetch<{ version_no: number }>(
        `knowledge/publications/${versionNo}/rollback`,
        {
          method: "POST",
          body: { reason: `Khôi phục trạng thái đã xuất bản từ phiên bản v${versionNo}` },
        },
      );
      setNotice(`Đã khôi phục thành phiên bản xuất bản mới v${res.version_no} (từ v${versionNo}).`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể khôi phục phiên bản.");
    } finally {
      setBusy(false);
    }
  };

  const approvedCount = revisions.filter((r) => r.status === "approved").length;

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
          <Link href="/destinations" className="ops-btn ops-btn-secondary ops-btn-sm">
            Xem trang điểm đến ↗
          </Link>
        </div>
      )}

      <div className="ops-tabs" role="tablist">
        <button
          type="button"
          className="ops-tab"
          data-active={tab === "revisions" ? "true" : "false"}
          onClick={() => setTab("revisions")}
        >
          Bản biên tập ({revisions.length})
        </button>
        <button
          type="button"
          className="ops-tab"
          data-active={tab === "catalog" ? "true" : "false"}
          onClick={() => setTab("catalog")}
        >
          Điểm đến ({coverage?.national_discovery_total ?? baselineTotal})
        </button>
        <button
          type="button"
          className="ops-tab"
          data-active={tab === "pilot" ? "true" : "false"}
          onClick={() => setTab("pilot")}
        >
          Hoạt động ({coverage?.pilot_eligible_activity_total ?? pilotTotal})
        </button>
        <button
          type="button"
          className="ops-tab"
          data-active={tab === "publications" ? "true" : "false"}
          onClick={() => setTab("publications")}
        >
          Đã xuất bản ({publications.length})
        </button>
      </div>

      {tab === "revisions" && (
        <div className="ops-card">
          <div className="ops-card-header">
            <div>
              <h2 className="ops-card-title">Bản biên tập</h2>
              <div className="ops-kpi-meta">
                Bản nháp → Chờ duyệt → Đã duyệt → Đã xuất bản. Khách hàng chỉ thấy bản đã xuất bản.
              </div>
            </div>
            <div className="ops-actions-row">
              {canEdit && (
                <button
                  type="button"
                  className="ops-btn ops-btn-secondary"
                  onClick={() => setDraftOpen(true)}
                >
                  + Tạo bản nháp mới
                </button>
              )}
              {canPublish && approvedCount > 0 && (
                <button
                  type="button"
                  disabled={busy}
                  className="ops-btn ops-btn-primary"
                  onClick={() => void handlePublishBatch()}
                >
                  Xuất bản {approvedCount} bản
                </button>
              )}
            </div>
          </div>

          {canPublish && approvedCount > 0 && (
            <div style={{ marginBottom: 14, maxWidth: 560 }}>
              <input
                type="text"
                className="ops-input"
                placeholder="Ghi chú phiên bản (tùy chọn)…"
                value={publishSummary}
                onChange={(e) => setPublishSummary(e.target.value)}
              />
            </div>
          )}

          <div className="ops-table-wrap">
            <table className="ops-table">
              <thead>
                <tr>
                  <th>Nguồn / Phạm vi</th>
                  <th>Tiêu đề &amp; Tóm tắt biên tập</th>
                  <th>Trạng thái</th>
                  <th>Trọng số</th>
                  <th>Cập nhật</th>
                  <th>Thao tác</th>
                </tr>
              </thead>
              <tbody>
                {revisions.length === 0 ? (
                  <tr>
                    <td colSpan={6}>Chưa có bản nháp. Mở tab Điểm đến để tạo bản nháp.</td>
                  </tr>
                ) : (
                  revisions.map((r) => (
                    <tr key={r.id}>
                      <td>
                        <div className="ops-mono">{entryLabel(r.source_entry_id)}</div>
                        <div className="ops-kpi-meta">
                          {SCOPE_LABELS[r.entity_scope] ?? "Khác"} · bản {r.revision_no}
                        </div>
                      </td>
                      <td>
                        <div style={{ fontWeight: 600 }}>{r.display_name}</div>
                        <div style={{ fontSize: 12.5, color: "#4c5a55", marginTop: 2 }}>
                          {r.editorial_summary}
                        </div>
                        {r.review_notes && (
                          <div className="ops-kpi-meta" style={{ marginTop: 4 }}>
                            Ghi chú duyệt: {r.review_notes}
                          </div>
                        )}
                      </td>
                      <td>
                        <StatusBadge status={r.status} />
                      </td>
                      <td>{r.editorial_weight}</td>
                      <td>{formatAdminDate(r.updated_at)}</td>
                      <td>
                        <div className="ops-actions-row">
                          {canEdit && (r.status === "draft" || r.status === "rejected") && (
                            <button
                              type="button"
                              className="ops-btn ops-btn-secondary ops-btn-sm"
                              onClick={() => void handleSubmitForReview(r.id)}
                            >
                              Gửi duyệt
                            </button>
                          )}
                          {canPublish && r.status === "in_review" && (
                            <button
                              type="button"
                              className="ops-btn ops-btn-primary ops-btn-sm"
                              onClick={() => {
                                setReviewTarget(r);
                                setReviewDecision("approve");
                                setReviewNotes("Đã đối chiếu nguồn và phê duyệt xuất bản.");
                              }}
                            >
                              Kiểm duyệt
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
      )}

      {tab === "catalog" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div className="ops-card">
            <div className="ops-card-header">
              <h2 className="ops-card-title">{clusters.length} cụm điểm đến ghép lịch trình</h2>
            </div>
            <div className="ops-grid-3">
              {clusters.map((c) => (
                <div key={c.source_entry_id} className="ops-card" style={{ boxShadow: "none", background: "#faf8f4" }}>
                  <div style={{ fontWeight: 700, fontSize: 16 }}>{c.display_name}</div>
                  <p style={{ fontSize: 13, color: "#4c5a55", margin: "8px 0 12px" }}>{c.tagline}</p>
                  {canEdit && (
                    <button
                      type="button"
                      className="ops-btn ops-btn-secondary ops-btn-sm"
                      onClick={() =>
                        openDraftFor("pilot_cluster", c.source_entry_id, c.display_name, c.tagline, c.tagline, c.story)
                      }
                    >
                      Biên tập bản nháp cụm này
                    </button>
                  )}
                </div>
              ))}
            </div>
          </div>

          <div className="ops-card">
            <div className="ops-card-header">
              <div>
                <h2 className="ops-card-title">
                  Danh mục {coverage?.national_discovery_total ?? "—"} điểm tham chiếu địa lý ({coverage?.province_count ?? "—"} tỉnh/đơn vị)
                </h2>
                <div className="ops-kpi-meta">
                  Hiển thị {baselineEntries.length} / {baselineTotal} mục khớp bộ lọc (
                  {coverage?.settlement_anchor_count ?? "—"} điểm neo đô thị · {coverage?.attraction_reference_count ?? "—"} điểm tham quan)
                </div>
              </div>
              <div className="ops-actions-row">
                <select
                  aria-label="Lọc theo tỉnh thành"
                  className="ops-select"
                  style={{ width: 200 }}
                  value={provinceFilter}
                  onChange={(e) => {
                    setProvinceFilter(e.target.value);
                    setCatalogOffset(0);
                  }}
                >
                  <option value="">Tất cả tỉnh/đơn vị</option>
                  {provinces.map((p) => (
                    <option key={p.code} value={p.code}>
                      {p.name}
                    </option>
                  ))}
                </select>
                <input
                  type="search"
                  className="ops-input"
                  style={{ width: 220 }}
                  placeholder="Lọc theo tên điểm hoặc mã…"
                  value={searchQ}
                  onChange={(e) => {
                    setSearchQ(e.target.value);
                    setCatalogOffset(0);
                  }}
                />
                <button type="button" className="ops-btn ops-btn-secondary ops-btn-sm" onClick={() => void loadAll()}>
                  Tìm
                </button>
              </div>
            </div>
            <div className="ops-table-wrap">
              <table className="ops-table">
                <thead>
                  <tr>
                    <th>Mã nguồn</th>
                    <th>Tên điểm tham chiếu</th>
                    <th>Tỉnh / Đơn vị</th>
                    <th>Phạm vi</th>
                    <th>Thao tác</th>
                  </tr>
                </thead>
                <tbody>
                  {baselineEntries.map((e) => (
                    <tr key={e.source_entry_id}>
                      <td className="ops-mono">{entryLabel(e.source_entry_id)}</td>
                      <td style={{ fontWeight: 600 }}>{e.name}</td>
                      <td>{e.province_name}</td>
                      <td>
                        <StatusBadge
                          status={e.planning_eligible ? "active" : "neutral"}
                          label={e.planning_eligible ? "Ghép lịch trình" : "Khám phá địa lý"}
                        />
                      </td>
                      <td>
                        {canEdit && (
                          <button
                            type="button"
                            className="ops-btn ops-btn-secondary ops-btn-sm"
                            onClick={() =>
                              openDraftFor(
                                "discovery_entry",
                                e.source_entry_id,
                                e.name,
                                `Biên tập thông tin xác thực cho ${e.name} tại ${e.province_name}.`,
                              )
                            }
                          >
                            Tạo bản nháp
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="ops-actions-row" style={{ marginTop: 12, justifyContent: "space-between" }}>
              <span className="ops-kpi-meta">
                Trang {Math.floor(catalogOffset / 50) + 1} / {Math.max(1, Math.ceil(baselineTotal / 50))}
              </span>
              <div className="ops-actions-row">
                <button
                  type="button"
                  className="ops-btn ops-btn-secondary ops-btn-sm"
                  disabled={catalogOffset === 0}
                  onClick={() => setCatalogOffset((prev) => Math.max(0, prev - 50))}
                >
                  ← Trang trước
                </button>
                <button
                  type="button"
                  className="ops-btn ops-btn-secondary ops-btn-sm"
                  disabled={catalogOffset + 50 >= baselineTotal}
                  onClick={() => setCatalogOffset((prev) => prev + 50)}
                >
                  Trang sau →
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {tab === "pilot" && (
        <div className="ops-card">
          <div className="ops-card-header">
            <div>
              <h2 className="ops-card-title">
                Kho {coverage?.pilot_eligible_activity_total ?? "—"} hoạt động thí điểm
              </h2>
              <div className="ops-kpi-meta">
                Hiển thị {pilotPlaces.length} / {pilotTotal} hoạt động khớp bộ lọc · Chỉnh sửa được lưu riêng, nguồn ODbL gốc giữ nguyên.
              </div>
            </div>
            <div className="ops-actions-row">
              <select
                aria-label="Lọc theo cụm thí điểm"
                className="ops-select"
                style={{ width: 190 }}
                value={pilotCluster}
                onChange={(e) => {
                  setPilotCluster(e.target.value as "all" | "hanoi" | "dalat" | "danang-hoian");
                  setPilotOffset(0);
                }}
              >
                <option value="all">Tất cả cụm</option>
                <option value="hanoi">Hà Nội</option>
                <option value="dalat">Đà Lạt</option>
                <option value="danang-hoian">Đà Nẵng – Hội An</option>
              </select>
              <input
                type="search"
                className="ops-input"
                style={{ width: 220 }}
                placeholder="Tìm tên hoạt động hoặc khu vực…"
                value={pilotSearchQ}
                onChange={(e) => {
                  setPilotSearchQ(e.target.value);
                  setPilotOffset(0);
                }}
              />
            </div>
          </div>
          <div className="ops-table-wrap">
            <table className="ops-table">
              <thead>
                <tr>
                  <th>Mã OSM</th>
                  <th>Tên hoạt động</th>
                  <th>Cụm / Khu vực</th>
                  <th>Phân loại</th>
                  <th>Chất lượng</th>
                  <th>Thao tác</th>
                </tr>
              </thead>
              <tbody>
                {pilotPlaces.map((p) => (
                  <tr key={p.id}>
                    <td className="ops-mono">{p.id}</td>
                    <td style={{ fontWeight: 600 }}>{p.name}</td>
                    <td>
                      {clusterLabel(p.cluster)} · {clusterLabel(p.area)}
                    </td>
                    <td>{TAXONOMY_LABELS[p.taxonomy] ?? "Điểm tham quan"}</td>
                    <td>
                      <StatusBadge
                        status={p.cms_overlaid ? "published" : "neutral"}
                        label={p.cms_overlaid ? `Hạng ${p.quality} · Đã sửa` : `Hạng ${p.quality}`}
                      />
                    </td>
                    <td>
                      {canEdit && (
                        <button
                          type="button"
                          className="ops-btn ops-btn-secondary ops-btn-sm"
                          onClick={() =>
                            openDraftFor(
                              "poi",
                              p.id,
                              p.name,
                              `Biên tập tên hiển thị và mô tả tiếng Việt cho ${p.source_name} (${clusterLabel(p.area)}).`,
                            )
                          }
                        >
                          Biên tập
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="ops-actions-row" style={{ marginTop: 12, justifyContent: "space-between" }}>
            <span className="ops-kpi-meta">
              Trang {Math.floor(pilotOffset / 40) + 1} / {Math.max(1, Math.ceil(pilotTotal / 40))}
            </span>
            <div className="ops-actions-row">
              <button
                type="button"
                className="ops-btn ops-btn-secondary ops-btn-sm"
                disabled={pilotOffset === 0}
                onClick={() => setPilotOffset((prev) => Math.max(0, prev - 40))}
              >
                ← Trang trước
              </button>
              <button
                type="button"
                className="ops-btn ops-btn-secondary ops-btn-sm"
                disabled={pilotOffset + 40 >= pilotTotal}
                onClick={() => setPilotOffset((prev) => prev + 40)}
              >
                Trang sau →
              </button>
            </div>
          </div>
        </div>
      )}

      {tab === "publications" && (
        <div className="ops-card">
          <div className="ops-card-header">
            <h2 className="ops-card-title">Phiên bản đã xuất bản</h2>
          </div>
          <div className="ops-table-wrap">
            <table className="ops-table">
              <thead>
                <tr>
                  <th>Phiên bản</th>
                  <th>Trạng thái</th>
                  <th>Tóm tắt thay đổi</th>
                  <th>Số mục</th>
                  <th>Mã SHA-256</th>
                  <th>Thời điểm</th>
                  <th>Thao tác</th>
                </tr>
              </thead>
              <tbody>
                {publications.length === 0 ? (
                  <tr>
                    <td colSpan={7}>Chưa xuất bản phiên bản nào. Khách hàng đang xem nội dung gốc.</td>
                  </tr>
                ) : (
                  publications.map((p) => (
                    <tr key={p.id}>
                      <td style={{ fontWeight: 700 }}>
                        v{p.version_no}
                        {p.rollback_from_version ? ` (từ v${p.rollback_from_version})` : ""}
                      </td>
                      <td>
                        <StatusBadge status={p.status} />
                      </td>
                      <td>{p.change_summary}</td>
                      <td>{p.entry_count}</td>
                      <td className="ops-mono">{p.snapshot_sha256.slice(0, 14)}…</td>
                      <td>{formatAdminDate(p.published_at)}</td>
                      <td>
                        {canPublish && p.status !== "published" && (
                          <button
                            type="button"
                            disabled={busy}
                            className="ops-btn ops-btn-secondary ops-btn-sm"
                            onClick={() => void handleRollback(p.version_no)}
                          >
                            Khôi phục bản này
                          </button>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <AdminModal open={draftOpen} title="Tạo bản nháp tri thức" onClose={() => setDraftOpen(false)}>
        <form onSubmit={handleCreateDraft} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div className="ops-grid-2">
            <div className="ops-field">
              <label className="ops-label" htmlFor="cms-scope">Phạm vi</label>
              <select id="cms-scope" className="ops-select" value={scope} onChange={(e) => setScope(e.target.value as "pilot_cluster" | "discovery_entry" | "poi")}>
                <option value="pilot_cluster">{SCOPE_LABELS.pilot_cluster}</option>
                <option value="discovery_entry">{SCOPE_LABELS.discovery_entry} có sẵn</option>
                <option value="poi">{SCOPE_LABELS.poi} mới có nguồn</option>
              </select>
            </div>
            <div className="ops-field">
              <label className="ops-label" htmlFor="cms-src-id">Mã nguồn</label>
              <input id="cms-src-id" type="text" required className="ops-input" value={sourceEntryId} onChange={(e) => setSourceEntryId(e.target.value)} />
            </div>
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="cms-name">Tên hiển thị biên tập</label>
            <input id="cms-name" type="text" required minLength={2} className="ops-input" value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="cms-summary">Tóm tắt biên tập (hiển thị sau khi xuất bản)</label>
            <textarea id="cms-summary" rows={3} required minLength={10} className="ops-textarea" value={summary} onChange={(e) => setSummary(e.target.value)} />
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="cms-tagline">Câu dẫn ngắn</label>
            <input id="cms-tagline" type="text" className="ops-input" value={tagline} onChange={(e) => setTagline(e.target.value)} />
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="cms-story">Câu chuyện điểm đến</label>
            <textarea id="cms-story" rows={3} className="ops-textarea" value={story} onChange={(e) => setStory(e.target.value)} />
          </div>
          <div className="ops-grid-2">
            <div className="ops-field">
              <label className="ops-label" htmlFor="cms-intents">Nhãn trải nghiệm (phân cách bằng dấu phẩy)</label>
              <input id="cms-intents" type="text" className="ops-input" value={intentsText} onChange={(e) => setIntentsText(e.target.value)} />
            </div>
            <div className="ops-field">
              <label className="ops-label" htmlFor="cms-weight">Trọng số biên tập (-100 đến 100)</label>
              <input id="cms-weight" type="number" min={-100} max={100} className="ops-input" value={weight} onChange={(e) => setWeight(Number(e.target.value))} />
            </div>
          </div>
          <div className="ops-actions-row" style={{ justifyContent: "flex-end" }}>
            <button type="button" className="ops-btn ops-btn-secondary" onClick={() => setDraftOpen(false)}>Hủy</button>
            <button type="submit" disabled={busy} className="ops-btn ops-btn-primary">
              {busy ? "Đang lưu…" : "Lưu bản nháp"}
            </button>
          </div>
        </form>
      </AdminModal>

      <AdminModal open={reviewTarget !== null} title="Kiểm duyệt bản ghi" onClose={() => setReviewTarget(null)}>
        {reviewTarget && (
          <form onSubmit={handleReviewSubmit} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div>
              <strong>{reviewTarget.display_name}</strong> ({entryLabel(reviewTarget.source_entry_id)} · bản {reviewTarget.revision_no})
              <p style={{ margin: "6px 0 0", fontSize: 13.5, color: "#4c5a55" }}>{reviewTarget.editorial_summary}</p>
            </div>
            <div className="ops-field">
              <label className="ops-label" htmlFor="rev-decision">Quyết định kiểm duyệt</label>
              <select id="rev-decision" className="ops-select" value={reviewDecision} onChange={(e) => setReviewDecision(e.target.value as "approve" | "reject")}>
                <option value="approve">Phê duyệt, sẵn sàng xuất bản</option>
                <option value="reject">Từ chối, trả về chỉnh sửa</option>
              </select>
            </div>
            <div className="ops-field">
              <label className="ops-label" htmlFor="rev-notes">Ghi chú kiểm duyệt (bắt buộc)</label>
              <textarea id="rev-notes" rows={3} required minLength={4} className="ops-textarea" value={reviewNotes} onChange={(e) => setReviewNotes(e.target.value)} />
            </div>
            <div className="ops-actions-row" style={{ justifyContent: "flex-end" }}>
              <button type="button" className="ops-btn ops-btn-secondary" onClick={() => setReviewTarget(null)}>Hủy</button>
              <button type="submit" disabled={busy} className="ops-btn ops-btn-primary">
                {busy ? "Đang lưu…" : "Xác nhận quyết định"}
              </button>
            </div>
          </form>
        )}
      </AdminModal>
    </>
  );
}

export default function AdminKnowledgePage() {
  return (
    <AdminShell
      title={ADMIN_PAGE_TITLES["/admin/knowledge"]}
      subtitle="Nội dung điểm đến có phiên bản và người duyệt riêng. Bản đã xuất bản hiển thị ngay cho khách hàng và Trợ lý ADORA."
      requiredPermissions={["knowledge.read"]}
    >
      <KnowledgeCmsWorkspace />
    </AdminShell>
  );
}
