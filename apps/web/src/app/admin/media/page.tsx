"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { AdminShell, StatusBadge, useAdminContext } from "@/components/admin/admin-shell";
import {
  ACTION_LABELS,
  ADMIN_PAGE_TITLES,
  STATUS_LABELS,
  adminFetch,
  adminMediaPreviewUrl,
  adminReplaceMedia,
  adminUploadMedia,
  adminUploadMediaBatch,
  clusterLabel,
  formatAdminDate,
  hasPermission,
} from "@/lib/admin-client";

interface MediaVariantInfo {
  variant_kind: "thumbnail" | "card" | "hero";
  mime_type: string;
  byte_size: number;
  width: number;
  height: number;
  sha256: string;
  storage_provider: string;
  version_no: number;
  preview_url: string;
  public_url: string | null;
}

interface MediaRevisionItem {
  id: string;
  version_no: number;
  operation_id: string;
  event_type: string;
  storage_provider: string;
  original_sha256: string;
  original_byte_size: number;
  variant_count?: number;
  notes: string | null;
  created_at: string;
}

interface MediaRow {
  id: string;
  target_slug: string;
  target_entry_id: string | null;
  entity_type:
    | "destination"
    | "activity"
    | "transport_flight"
    | "transport_coach"
    | "transport_local"
    | "accommodation_area";
  entity_id: string;
  category: "hero" | "gallery" | "activity" | "transport" | "accommodation" | "editorial";
  is_representative: boolean;
  storage_provider: "local" | "r2";
  storage_bucket: string | null;
  mime_type: string;
  byte_size: number;
  width: number | null;
  height: number | null;
  sha256: string;
  processing_status: string;
  version_no: number;
  revision_no: number;
  alt_text: string;
  caption: string;
  display_order: number;
  source_reference: string | null;
  source_creator: string;
  rights_holder: string | null;
  license_code: string;
  attribution_text: string;
  allowed_scope: "internal_only" | "customer_presentation" | "restricted";
  status: string;
  review_notes: string | null;
  published_at: string | null;
  withdrawn_at: string | null;
  withdrawal_reason: string | null;
  public_url: string | null;
  preview_url: string;
  variants: Partial<Record<"thumbnail" | "card" | "hero", MediaVariantInfo>>;
  revisions?: MediaRevisionItem[];
  created_at: string;
  updated_at: string;
}

interface StorageStatusSummary {
  active_provider: "local" | "r2";
  r2_enabled: boolean;
  r2_bucket_name: string | null;
  r2_region: string | null;
  r2_public_access: boolean;
  r2_live_test_enabled: boolean;
  r2_live_campaign_id: string | null;
  r2_campaign_summary: {
    source_images_used?: number;
    max_source_images?: number;
    objects_created_count?: number;
    max_objects?: number;
    api_attempts_used?: number;
    max_api_attempts?: number;
  } | null;
  limits: {
    max_upload_mb: number;
    max_batch_files: number;
    max_image_pixels: number;
    optimized_format: string;
    webp_quality: number;
    thumbnail_width: number;
    card_width: number;
    hero_width: number;
  };
}

interface AssociableEntity {
  entity_type: MediaRow["entity_type"];
  entity_id: string;
  target_slug: string;
  label: string;
}

interface AssociableEntitiesResponse {
  destinations: AssociableEntity[];
  activities: AssociableEntity[];
  transport: AssociableEntity[];
  accommodation: AssociableEntity[];
}

const ENTITY_TYPE_LABELS: Record<MediaRow["entity_type"], string> = {
  destination: "Điểm đến",
  activity: "Hoạt động",
  transport_flight: "Máy bay mô phỏng",
  transport_coach: "Xe khách mô phỏng",
  transport_local: "Di chuyển nội vùng",
  accommodation_area: "Khu vực lưu trú",
};

const CATEGORY_LABELS: Record<MediaRow["category"], string> = {
  hero: "Ảnh chính",
  gallery: "Bộ sưu tập",
  activity: "Hoạt động",
  transport: "Di chuyển",
  accommodation: "Lưu trú",
  editorial: "Biên tập",
};

const VARIANT_LABELS: Record<MediaVariantInfo["variant_kind"], string> = {
  thumbnail: "Nhỏ",
  card: "Vừa",
  hero: "Lớn",
};

const REVISION_EVENT_LABELS: Record<string, string> = {
  uploaded: "Tải lên",
  replaced: "Thay ảnh",
  metadata_updated: "Sửa thông tin",
  submitted: "Gửi duyệt",
  approved: "Đã duyệt",
  published: "Xuất bản",
  withdrawn: "Gỡ hiển thị",
  rejected: "Từ chối",
  archived: "Lưu trữ",
};

function providerLabel(provider: string): string {
  return provider === "r2" ? "Đám mây" : "Nội bộ";
}

function formatKb(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  return `${(bytes / 1024).toFixed(1)} KB`;
}

function MediaWorkspace() {
  const { staff } = useAdminContext();
  const canPublish = hasPermission(staff, "knowledge.publish");

  const [items, setItems] = useState<MediaRow[]>([]);
  const [total, setTotal] = useState(0);
  const [storage, setStorage] = useState<StorageStatusSummary | null>(null);
  const [entities, setEntities] = useState<AssociableEntitiesResponse | null>(null);
  const [selected, setSelected] = useState<MediaRow | null>(null);
  const [previewVariant, setPreviewVariant] = useState<"thumbnail" | "card" | "hero">("card");
  const [viewMode, setViewMode] = useState<"grid" | "list">("grid");

  // Filters
  const [searchQ, setSearchQ] = useState("");
  const [filterStatus, setFilterStatus] = useState("all");
  const [filterEntityType, setFilterEntityType] = useState("all");
  const [filterProvider, setFilterProvider] = useState("all");

  // Upload state (supports single & multi-file batch up to 10 files)
  const [files, setFiles] = useState<File[]>([]);
  const [entityType, setEntityType] = useState<MediaRow["entity_type"]>("destination");
  const [entityId, setEntityId] = useState("da-lat");
  const [targetSlug, setTargetSlug] = useState("da-lat");
  const [category, setCategory] = useState<MediaRow["category"]>("hero");
  const [altText, setAltText] = useState("");
  const [caption, setCaption] = useState("");
  const [sourceReference, setSourceReference] = useState("Kho tư liệu biên tập ADORA");
  const [creator, setCreator] = useState("Nhóm ảnh biên tập ADORA");
  const [rightsHolder, setRightsHolder] = useState("ADORA");
  const [licenseCode, setLicenseCode] = useState("CC-BY-4.0");
  const [attribution, setAttribution] = useState("Ảnh tư liệu ADORA · CC-BY-4.0");
  const [allowedScope, setAllowedScope] =
    useState<"internal_only" | "customer_presentation">("customer_presentation");
  const [isRepresentative, setIsRepresentative] = useState(true);

  // Edit & Replace state for selected asset
  const [editAlt, setEditAlt] = useState("");
  const [editCaption, setEditCaption] = useState("");
  const [editCategory, setEditCategory] = useState<MediaRow["category"]>("gallery");
  const [editOrder, setEditOrder] = useState(0);
  const [editRep, setEditRep] = useState(false);
  const [editLicense, setEditLicense] = useState("");
  const [editAttribution, setEditAttribution] = useState("");
  const [editSourceRef, setEditSourceRef] = useState("");
  const [replaceFile, setReplaceFile] = useState<File | null>(null);
  const [replaceNotes, setReplaceNotes] = useState("");

  const [busy, setBusy] = useState(false);
  const [checkingStorage, setCheckingStorage] = useState(false);
  const [storageProbeMsg, setStorageProbeMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [res, ent] = await Promise.all([
        adminFetch<{ items: MediaRow[]; total?: number; storage?: StorageStatusSummary }>("media", {
          query: {
            status: filterStatus !== "all" ? filterStatus : undefined,
            entity_type: filterEntityType !== "all" ? filterEntityType : undefined,
            storage_provider: filterProvider !== "all" ? filterProvider : undefined,
            q: searchQ.trim() || undefined,
          },
        }),
        adminFetch<AssociableEntitiesResponse>("media/entities"),
      ]);
      setItems(res.items);
      setTotal(res.total ?? res.items.length);
      if (res.storage) setStorage(res.storage);
      setEntities(ent);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải thư viện ảnh.");
    }
  }, [filterEntityType, filterProvider, filterStatus, searchQ]);

  useEffect(() => {
    const t = window.setTimeout(() => {
      void load();
    }, 0);
    return () => window.clearTimeout(t);
  }, [load]);

  const entityOptions = useMemo<AssociableEntity[]>(() => {
    if (!entities) return [];
    if (entityType === "destination") return entities.destinations;
    if (entityType === "activity") return entities.activities;
    if (entityType === "accommodation_area") return entities.accommodation;
    return entities.transport.filter((item) => item.entity_type === entityType);
  }, [entities, entityType]);

  const handleEntityTypeChange = (nextType: MediaRow["entity_type"]) => {
    setEntityType(nextType);
    const list =
      nextType === "destination"
        ? entities?.destinations ?? []
        : nextType === "activity"
          ? entities?.activities ?? []
          : nextType === "accommodation_area"
            ? entities?.accommodation ?? []
            : (entities?.transport ?? []).filter((item) => item.entity_type === nextType);
    if (list[0]) {
      setEntityId(list[0].entity_id);
      setTargetSlug(list[0].target_slug);
    }
    if (nextType === "activity") setCategory("activity");
    else if (nextType === "accommodation_area") setCategory("accommodation");
    else if (nextType.startsWith("transport_")) setCategory("transport");
    else setCategory("hero");
  };

  const openDetail = async (id: string) => {
    setError(null);
    try {
      const detail = await adminFetch<MediaRow>(`media/${id}`);
      setSelected(detail);
      setEditAlt(detail.alt_text);
      setEditCaption(detail.caption);
      setEditCategory(detail.category);
      setEditOrder(detail.display_order);
      setEditRep(detail.is_representative);
      setEditLicense(detail.license_code);
      setEditAttribution(detail.attribution_text);
      setEditSourceRef(detail.source_reference ?? "");
      setReplaceFile(null);
      setReplaceNotes("");
      setPreviewVariant("card");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải chi tiết ảnh.");
    }
  };

  const handleCheckStorage = async () => {
    setCheckingStorage(true);
    setStorageProbeMsg(null);
    setError(null);
    try {
      const res = await adminFetch<{
        ok: boolean;
        provider: string;
        bucket: string | null;
        status_code: string;
        detail: string;
      }>("media/check-storage", { method: "POST" });
      setStorageProbeMsg(
        res.ok
          ? "Kết nối lưu trữ ổn định."
          : "Không kết nối được kho lưu trữ. Kiểm tra cấu hình rồi thử lại.",
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể kiểm tra kết nối lưu trữ.");
    } finally {
      setCheckingStorage(false);
    }
  };

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (files.length === 0) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      if (files.length === 1) {
        const fd = new FormData();
        fd.append("file", files[0]!);
        fd.append("target_slug", targetSlug);
        fd.append("entity_type", entityType);
        fd.append("entity_id", entityId);
        fd.append("category", category);
        fd.append("alt_text", altText.trim());
        fd.append("caption", caption.trim());
        fd.append("source_reference", sourceReference.trim());
        fd.append("source_creator", creator.trim());
        fd.append("rights_holder", rightsHolder.trim());
        fd.append("license_code", licenseCode.trim());
        fd.append("attribution_text", attribution.trim());
        fd.append("allowed_scope", allowedScope);
        fd.append("is_representative", String(isRepresentative));
        const created = await adminUploadMedia<MediaRow>(fd);
        setNotice("Đã tải ảnh lên, tạo 3 cỡ WebP và lưu ở dạng bản nháp.");
        await load();
        await openDetail(created.id);
      } else {
        const fd = new FormData();
        for (const f of files) fd.append("files", f);
        fd.append("target_slug", targetSlug);
        fd.append("entity_type", entityType);
        fd.append("entity_id", entityId);
        fd.append("category", category);
        fd.append("alt_text", altText.trim());
        fd.append("caption", caption.trim());
        fd.append("source_reference", sourceReference.trim());
        fd.append("source_creator", creator.trim());
        fd.append("rights_holder", rightsHolder.trim());
        fd.append("license_code", licenseCode.trim());
        fd.append("attribution_text", attribution.trim());
        fd.append("allowed_scope", allowedScope);
        fd.append("first_is_representative", String(isRepresentative));
        const batch = await adminUploadMediaBatch<{
          uploaded_count: number;
          failed_count: number;
          uploaded: MediaRow[];
          failed: Array<{ filename: string; error: string }>;
        }>(fd);
        setNotice(
          `Tải hàng loạt hoàn tất: ${batch.uploaded_count} ảnh thành công, ${batch.failed_count} ảnh lỗi.`,
        );
        if (batch.failed.length > 0) {
          setError(batch.failed.map((f) => `${f.filename}: ${f.error}`).join(" · "));
        }
        await load();
        if (batch.uploaded[0]) await openDetail(batch.uploaded[0].id);
      }
      setFiles([]);
      setAltText("");
      setCaption("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải ảnh lên.");
    } finally {
      setBusy(false);
    }
  };

  const handleSaveMetadata = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      const updated = await adminFetch<MediaRow>(`media/${selected.id}`, {
        method: "PATCH",
        body: {
          expected_revision_no: selected.revision_no,
          alt_text: editAlt.trim(),
          caption: editCaption.trim(),
          category: editCategory,
          display_order: editOrder,
          is_representative: editRep,
          license_code: editLicense.trim(),
          attribution_text: editAttribution.trim(),
          source_reference: editSourceRef.trim(),
        },
      });
      setNotice(`Đã lưu thông tin ảnh (lần sửa ${updated.revision_no}).`);
      await load();
      await openDetail(updated.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể lưu thông tin ảnh.");
    } finally {
      setBusy(false);
    }
  };

  const handleReplaceImage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected || !replaceFile) return;
    setBusy(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.append("file", replaceFile);
      fd.append("expected_revision_no", String(selected.revision_no));
      if (replaceNotes.trim()) fd.append("notes", replaceNotes.trim());
      const updated = await adminReplaceMedia<MediaRow>(selected.id, fd);
      setNotice(`Đã thay ảnh, phiên bản hiện tại là v${updated.version_no}.`);
      setReplaceFile(null);
      setReplaceNotes("");
      await load();
      await openDetail(updated.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể thay ảnh.");
    } finally {
      setBusy(false);
    }
  };

  const transition = async (id: string, action: string, rev?: number) => {
    setError(null);
    try {
      await adminFetch(`media/${id}/transition`, {
        method: "POST",
        body: {
          action,
          review_notes: `${ACTION_LABELS[action]} ảnh từ thư viện`,
          ...(rev ? { expected_revision_no: rev } : {}),
        },
      });
      setNotice(`Đã ${ACTION_LABELS[action]?.toLowerCase()} ảnh.`);
      await load();
      if (selected?.id === id) await openDetail(id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể đổi trạng thái ảnh.");
    }
  };

  const activeVariantInfo = selected?.variants?.[previewVariant];
  const savingsPct =
    selected && activeVariantInfo && selected.byte_size > 0
      ? Math.max(0, Math.round((1 - activeVariantInfo.byte_size / selected.byte_size) * 100))
      : null;

  return (
    <div data-admin-media-root style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      {/* Storage status (no credentials exposed) */}
      <div className="ops-card" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 12,
          }}
        >
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 10 }}>
            <StatusBadge
              status={storage?.active_provider === "r2" ? "success" : "info"}
              label={
                storage?.active_provider === "r2" ? "Lưu trữ đám mây riêng tư" : "Lưu trữ nội bộ"
              }
            />
            {storage?.r2_live_test_enabled && storage.r2_live_campaign_id ? (
              <StatusBadge
                status="warn"
                label={`Đợt kiểm thử: ${storage.r2_campaign_summary?.objects_created_count ?? 0}/${storage.r2_campaign_summary?.max_objects ?? 20} tệp`}
              />
            ) : null}
            <span className="ops-kpi-meta">
              WebP chất lượng {storage?.limits.webp_quality ?? 85} · 480 / 960 / 1920px · Tối đa{" "}
              {storage?.limits.max_upload_mb ?? 15} MB/ảnh · {storage?.limits.max_batch_files ?? 10}{" "}
              ảnh/lô
            </span>
          </div>
          <button
            type="button"
            className="ops-btn ops-btn-secondary ops-btn-sm"
            disabled={checkingStorage}
            onClick={() => void handleCheckStorage()}
          >
            {checkingStorage ? "Đang kiểm tra…" : "Kiểm tra kết nối lưu trữ"}
          </button>
        </div>
        {storageProbeMsg ? (
          <div className="ops-banner" data-tone="info" style={{ margin: 0 }}>
            <span>{storageProbeMsg}</span>
          </div>
        ) : null}
      </div>

      {error ? (
        <div className="ops-banner" data-tone="danger" role="alert">
          <span>{error}</span>
        </div>
      ) : null}
      {notice ? (
        <div className="ops-banner" data-tone="success">
          <span>{notice}</span>
        </div>
      ) : null}

      {/* Multi-upload & Entity Association Form */}
      <form
        onSubmit={handleUpload}
        className="ops-card"
        style={{ display: "flex", flexDirection: "column", gap: 14 }}
      >
        <div className="ops-card-header" style={{ marginBottom: 0 }}>
          <h2 className="ops-card-title">
            Tải ảnh lên (JPEG / PNG / WebP)
          </h2>
          <span className="ops-kpi-meta">
            Ảnh được xoay đúng chiều, xóa vị trí GPS và tạo 3 cỡ WebP. Bản gốc giữ riêng tư.
          </span>
        </div>

        <div className="ops-grid-3">
          <div className="ops-field">
            <label className="ops-label" htmlFor="media-file">
              Chọn 1 hoặc nhiều ảnh ({files.length} đã chọn)
            </label>
            <input
              id="media-file"
              type="file"
              multiple
              accept="image/webp,image/jpeg,image/png"
              required
              className="ops-input"
              onChange={(e) => setFiles(Array.from(e.target.files ?? []))}
            />
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="media-entity-type">
              Loại đối tượng gắn kết
            </label>
            <select
              id="media-entity-type"
              className="ops-select"
              value={entityType}
              onChange={(e) => handleEntityTypeChange(e.target.value as MediaRow["entity_type"])}
            >
              {Object.entries(ENTITY_TYPE_LABELS).map(([k, label]) => (
                <option key={k} value={k}>
                  {label}
                </option>
              ))}
            </select>
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="media-entity-id">
              Đối tượng trong ADORA
            </label>
            <select
              id="media-entity-id"
              className="ops-select"
              value={entityId}
              onChange={(e) => {
                const chosen = entityOptions.find((o) => o.entity_id === e.target.value);
                setEntityId(e.target.value);
                if (chosen) setTargetSlug(chosen.target_slug);
              }}
            >
              {entityOptions.length === 0 ? (
                <option value={entityId}>{entityId}</option>
              ) : (
                entityOptions.map((opt) => (
                  <option key={`${opt.entity_type}:${opt.entity_id}`} value={opt.entity_id}>
                    {opt.label}
                  </option>
                ))
              )}
            </select>
          </div>
        </div>

        <div className="ops-grid-3">
          <div className="ops-field">
            <label className="ops-label" htmlFor="media-category">
              Danh mục ảnh
            </label>
            <select
              id="media-category"
              className="ops-select"
              value={category}
              onChange={(e) => setCategory(e.target.value as MediaRow["category"])}
            >
              {Object.entries(CATEGORY_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="media-scope">
              Phạm vi sử dụng
            </label>
            <select
              id="media-scope"
              className="ops-select"
              value={allowedScope}
              onChange={(e) =>
                setAllowedScope(e.target.value as "internal_only" | "customer_presentation")
              }
            >
              <option value="customer_presentation">Hiển thị khách hàng (cần duyệt &amp; xuất bản)</option>
              <option value="internal_only">Chỉ dùng nội bộ</option>
            </select>
          </div>
          <div className="ops-field" style={{ justifyContent: "flex-end" }}>
            <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13 }}>
              <input
                type="checkbox"
                checked={isRepresentative}
                onChange={(e) => setIsRepresentative(e.target.checked)}
              />
              Đặt làm ảnh đại diện
            </label>
          </div>
        </div>

        <div className="ops-grid-2">
          <div className="ops-field">
            <label className="ops-label" htmlFor="media-alt">
              Mô tả thay thế
            </label>
            <input
              id="media-alt"
              type="text"
              required
              minLength={3}
              className="ops-input"
              value={altText}
              onChange={(e) => setAltText(e.target.value)}
              placeholder="Đồi thông sáng sớm tại Đà Lạt"
            />
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="media-cap">
              Chú thích hiển thị
            </label>
            <input
              id="media-cap"
              type="text"
              required
              minLength={3}
              className="ops-input"
              value={caption}
              onChange={(e) => setCaption(e.target.value)}
              placeholder="Không gian sương sớm tại Đà Lạt"
            />
          </div>
        </div>

        <div className="ops-grid-3">
          <div className="ops-field">
            <label className="ops-label" htmlFor="media-creator">
              Tác giả / Nguồn tạo ảnh
            </label>
            <input
              id="media-creator"
              type="text"
              required
              className="ops-input"
              value={creator}
              onChange={(e) => setCreator(e.target.value)}
            />
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="media-lic">
              Mã giấy phép
            </label>
            <input
              id="media-lic"
              type="text"
              required
              className="ops-input"
              value={licenseCode}
              onChange={(e) => setLicenseCode(e.target.value)}
            />
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="media-attr">
              Ghi công
            </label>
            <input
              id="media-attr"
              type="text"
              required
              className="ops-input"
              value={attribution}
              onChange={(e) => setAttribution(e.target.value)}
            />
          </div>
        </div>

        <div className="ops-grid-2">
          <div className="ops-field">
            <label className="ops-label" htmlFor="media-src-ref">
              Nguồn tham chiếu
            </label>
            <input
              id="media-src-ref"
              type="text"
              className="ops-input"
              value={sourceReference}
              onChange={(e) => setSourceReference(e.target.value)}
            />
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="media-rights">
              Chủ sở hữu quyền
            </label>
            <input
              id="media-rights"
              type="text"
              className="ops-input"
              value={rightsHolder}
              onChange={(e) => setRightsHolder(e.target.value)}
            />
          </div>
        </div>

        <div>
          <button
            type="submit"
            disabled={busy || files.length === 0}
            className="ops-btn ops-btn-primary"
          >
            {busy
              ? "Đang tối ưu và tải lên…"
              : files.length > 1
                ? `Tải lên ${files.length} ảnh`
                : "Tải ảnh lên"}
          </button>
        </div>
      </form>

      {/* Filter Toolbar & Library View */}
      <div className="ops-card" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 10,
          }}
        >
          <h2 className="ops-card-title" style={{ margin: 0 }}>
            Ảnh trong thư viện (
            {total > items.length ? `hiển thị ${items.length} trong ${total}` : items.length})
          </h2>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            <input
              type="search"
              placeholder="Tìm chú thích, giấy phép…"
              className="ops-input"
              style={{ width: 210 }}
              value={searchQ}
              onChange={(e) => setSearchQ(e.target.value)}
            />
            <select
              className="ops-select"
              value={filterStatus}
              onChange={(e) => setFilterStatus(e.target.value)}
            >
              <option value="all">Mọi trạng thái</option>
              {["draft", "in_review", "approved", "published", "withdrawn"].map((value) => (
                <option key={value} value={value}>
                  {STATUS_LABELS[value]}
                </option>
              ))}
            </select>
            <select
              className="ops-select"
              value={filterEntityType}
              onChange={(e) => setFilterEntityType(e.target.value)}
            >
              <option value="all">Mọi loại đối tượng</option>
              {Object.entries(ENTITY_TYPE_LABELS).map(([k, label]) => (
                <option key={k} value={k}>
                  {label}
                </option>
              ))}
            </select>
            <select
              className="ops-select"
              value={filterProvider}
              onChange={(e) => setFilterProvider(e.target.value)}
            >
              <option value="all">Mọi lưu trữ</option>
              <option value="r2">Đám mây</option>
              <option value="local">Nội bộ</option>
            </select>
            <button
              type="button"
              className="ops-btn ops-btn-secondary ops-btn-sm"
              onClick={() => setViewMode((v) => (v === "grid" ? "list" : "grid"))}
            >
              {viewMode === "grid" ? "Xem dạng bảng" : "Xem dạng lưới"}
            </button>
          </div>
        </div>

        {items.length === 0 ? (
          <p className="ops-kpi-meta">Chưa có ảnh nào khớp bộ lọc.</p>
        ) : viewMode === "grid" ? (
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))",
              gap: 14,
            }}
          >
            {items.map((m) => (
              <div
                key={m.id}
                data-media-card={m.id}
                style={{
                  border:
                    selected?.id === m.id ? "2px solid #244035" : "1px solid #d9d2c4",
                  background: "#fbf9f4",
                  display: "flex",
                  flexDirection: "column",
                  overflow: "hidden",
                }}
              >
                <div
                  style={{
                    position: "relative",
                    aspectRatio: "16 / 10",
                    background: "#131f1a",
                    cursor: "pointer",
                  }}
                  onClick={() => void openDetail(m.id)}
                >
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={adminMediaPreviewUrl(m.id, "thumbnail", m.version_no)}
                    alt={m.alt_text}
                    style={{ width: "100%", height: "100%", objectFit: "cover", display: "block" }}
                  />
                  <span
                    style={{
                      position: "absolute",
                      top: 8,
                      left: 8,
                      background: m.storage_provider === "r2" ? "#163529" : "#2f3533",
                      color: "#f5efe2",
                      fontSize: 10,
                      padding: "2px 6px",
                      letterSpacing: "0.08em",
                      textTransform: "uppercase",
                    }}
                  >
                    {providerLabel(m.storage_provider)} · v{m.version_no}
                  </span>
                  {m.is_representative ? (
                    <span
                      style={{
                        position: "absolute",
                        top: 8,
                        right: 8,
                        background: "#b89456",
                        color: "#111a16",
                        fontSize: 10,
                        fontWeight: 700,
                        padding: "2px 6px",
                      }}
                    >
                      ĐẠI DIỆN
                    </span>
                  ) : null}
                </div>
                <div style={{ padding: 12, display: "flex", flexDirection: "column", gap: 6 }}>
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: 6,
                    }}
                  >
                    <span style={{ fontSize: 12, fontWeight: 700 }}>
                      {ENTITY_TYPE_LABELS[m.entity_type]} · {clusterLabel(m.entity_id)}
                    </span>
                    <StatusBadge status={m.status} />
                  </div>
                  <div style={{ fontSize: 13, fontWeight: 600 }}>{m.caption}</div>
                  <div className="ops-kpi-meta">
                    {m.width && m.height ? `${m.width}×${m.height}px · ` : ""}
                    Gốc {formatKb(m.byte_size)}
                    {m.variants?.card ? ` → WebP ${formatKb(m.variants.card.byte_size)}` : ""}
                  </div>
                  <div className="ops-actions-row" style={{ marginTop: 4 }}>
                    <button
                      type="button"
                      className="ops-btn ops-btn-secondary ops-btn-sm"
                      onClick={() => void openDetail(m.id)}
                    >
                      Chi tiết
                    </button>
                    {m.status === "draft" && (
                      <button
                        type="button"
                        className="ops-btn ops-btn-secondary ops-btn-sm"
                        onClick={() => void transition(m.id, "submit", m.revision_no)}
                      >
                        Gửi duyệt
                      </button>
                    )}
                    {canPublish && m.status === "in_review" && (
                      <button
                        type="button"
                        className="ops-btn ops-btn-primary ops-btn-sm"
                        onClick={() => void transition(m.id, "approve", m.revision_no)}
                      >
                        Phê duyệt
                      </button>
                    )}
                    {canPublish && (m.status === "approved" || m.status === "withdrawn") && (
                      <button
                        type="button"
                        className="ops-btn ops-btn-primary ops-btn-sm"
                        onClick={() => void transition(m.id, "publish", m.revision_no)}
                      >
                        Xuất bản
                      </button>
                    )}
                    {canPublish && m.status === "published" && (
                      <button
                        type="button"
                        className="ops-btn ops-btn-secondary ops-btn-sm"
                        onClick={() => void transition(m.id, "withdraw", m.revision_no)}
                      >
                        Gỡ hiển thị
                      </button>
                    )}
                  </div>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="ops-table-wrap">
            <table className="ops-table">
              <thead>
                <tr>
                  <th>Xem trước</th>
                  <th>Đối tượng</th>
                  <th>Chú thích &amp; Giấy phép</th>
                  <th>Cỡ ảnh WebP</th>
                  <th>Trạng thái</th>
                  <th>Thao tác</th>
                </tr>
              </thead>
              <tbody>
                {items.map((m) => (
                  <tr key={m.id}>
                    <td>
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img
                        src={adminMediaPreviewUrl(m.id, "thumbnail", m.version_no)}
                        alt={m.alt_text}
                        style={{ width: 72, height: 48, objectFit: "cover", cursor: "pointer" }}
                        onClick={() => void openDetail(m.id)}
                      />
                    </td>
                    <td>
                      <div style={{ fontWeight: 600 }}>
                        {ENTITY_TYPE_LABELS[m.entity_type]} · {clusterLabel(m.entity_id)}
                      </div>
                      <div className="ops-mono" style={{ color: "#6f7c77" }}>
                        {providerLabel(m.storage_provider)} · v{m.version_no} · lần sửa {m.revision_no} ·{" "}
                        {formatKb(m.byte_size)}
                      </div>
                    </td>
                    <td>
                      <div style={{ fontWeight: 600 }}>{m.caption}</div>
                      <div className="ops-kpi-meta">
                        {m.license_code} · {m.attribution_text}
                      </div>
                    </td>
                    <td className="ops-mono" style={{ fontSize: 11 }}>
                      {m.variants?.thumbnail ? `Nhỏ: ${formatKb(m.variants.thumbnail.byte_size)} ` : ""}
                      {m.variants?.card ? `Vừa: ${formatKb(m.variants.card.byte_size)} ` : ""}
                      {m.variants?.hero ? `Lớn: ${formatKb(m.variants.hero.byte_size)}` : ""}
                    </td>
                    <td>
                      <StatusBadge status={m.status} />
                    </td>
                    <td>
                      <div className="ops-actions-row">
                        <button
                          type="button"
                          className="ops-btn ops-btn-secondary ops-btn-sm"
                          onClick={() => void openDetail(m.id)}
                        >
                          Chi tiết
                        </button>
                        {m.status === "draft" && (
                          <button
                            type="button"
                            className="ops-btn ops-btn-secondary ops-btn-sm"
                            onClick={() => void transition(m.id, "submit", m.revision_no)}
                          >
                            Gửi duyệt
                          </button>
                        )}
                        {canPublish && m.status === "in_review" && (
                          <button
                            type="button"
                            className="ops-btn ops-btn-primary ops-btn-sm"
                            onClick={() => void transition(m.id, "approve", m.revision_no)}
                          >
                            Phê duyệt
                          </button>
                        )}
                        {canPublish && (m.status === "approved" || m.status === "withdrawn") && (
                          <button
                            type="button"
                            className="ops-btn ops-btn-primary ops-btn-sm"
                            onClick={() => void transition(m.id, "publish", m.revision_no)}
                          >
                            Xuất bản
                          </button>
                        )}
                        {canPublish && m.status === "published" && (
                          <button
                            type="button"
                            className="ops-btn ops-btn-secondary ops-btn-sm"
                            onClick={() => void transition(m.id, "withdraw", m.revision_no)}
                          >
                            Gỡ hiển thị
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Selected Asset Inspector: Preview Variants, Edit Metadata, Versioned Replacement, Revision History */}
      {selected ? (
        <div
          className="ops-card"
          data-media-inspector={selected.id}
          style={{ display: "flex", flexDirection: "column", gap: 16 }}
        >
          <div className="ops-card-header" style={{ marginBottom: 0 }}>
            <div>
              <h2 className="ops-card-title">
                Chi tiết ảnh · phiên bản {selected.version_no}
              </h2>
              <span className="ops-kpi-meta">
                Lưu trữ: {providerLabel(selected.storage_provider)} · SHA-256 gốc:{" "}
                <code>{selected.sha256.slice(0, 16)}…</code>
              </span>
            </div>
            <button
              type="button"
              className="ops-btn ops-btn-secondary ops-btn-sm"
              onClick={() => setSelected(null)}
            >
              Đóng
            </button>
          </div>

          <div className="ops-grid-2">
            {/* Left: Authorized Preview & Variant Metrics */}
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              <div style={{ display: "flex", gap: 6 }}>
                {(["thumbnail", "card", "hero"] as const).map((vk) => (
                  <button
                    key={vk}
                    type="button"
                    className={
                      previewVariant === vk
                        ? "ops-btn ops-btn-primary ops-btn-sm"
                        : "ops-btn ops-btn-secondary ops-btn-sm"
                    }
                    onClick={() => setPreviewVariant(vk)}
                  >
                    {VARIANT_LABELS[vk]}
                  </button>
                ))}
              </div>
              <div
                style={{
                  position: "relative",
                  aspectRatio: "16 / 10",
                  background: "#121d18",
                  overflow: "hidden",
                }}
              >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={adminMediaPreviewUrl(selected.id, previewVariant, selected.version_no)}
                  alt={selected.alt_text}
                  style={{ width: "100%", height: "100%", objectFit: "contain", display: "block" }}
                />
              </div>
              {activeVariantInfo ? (
                <div className="ops-kpi-meta">
                  Cỡ <strong>{VARIANT_LABELS[activeVariantInfo.variant_kind]}</strong>:{" "}
                  {activeVariantInfo.width}×{activeVariantInfo.height}px ·{" "}
                  {activeVariantInfo.mime_type === "image/webp" ? "WebP" : activeVariantInfo.mime_type} ·{" "}
                  {formatKb(activeVariantInfo.byte_size)}
                  {savingsPct !== null ? ` (giảm ~${savingsPct}% so với bản gốc)` : ""} · SHA-256{" "}
                  <code>{activeVariantInfo.sha256.slice(0, 12)}…</code>
                </div>
              ) : null}

              {/* Versioned Image Replacement */}
              <form
                onSubmit={handleReplaceImage}
                style={{
                  borderTop: "1px solid #dfd8cb",
                  paddingTop: 12,
                  display: "flex",
                  flexDirection: "column",
                  gap: 8,
                }}
              >
                <strong style={{ fontSize: 13 }}>Thay ảnh (tạo phiên bản mới, giữ bản cũ)</strong>
                <input
                  type="file"
                  accept="image/webp,image/jpeg,image/png"
                  className="ops-input"
                  onChange={(e) => setReplaceFile(e.target.files?.[0] ?? null)}
                />
                <input
                  type="text"
                  placeholder="Ghi chú lý do thay ảnh…"
                  className="ops-input"
                  value={replaceNotes}
                  onChange={(e) => setReplaceNotes(e.target.value)}
                />
                <button
                  type="submit"
                  disabled={busy || !replaceFile}
                  className="ops-btn ops-btn-secondary ops-btn-sm"
                >
                  Thay ảnh
                </button>
              </form>
            </div>

            {/* Right: Metadata Editor & Revision History */}
            <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              <form
                onSubmit={handleSaveMetadata}
                style={{ display: "flex", flexDirection: "column", gap: 10 }}
              >
                <div className="ops-field">
                  <label className="ops-label">Mô tả thay thế</label>
                  <input
                    className="ops-input"
                    value={editAlt}
                    onChange={(e) => setEditAlt(e.target.value)}
                    required
                  />
                </div>
                <div className="ops-field">
                  <label className="ops-label">Chú thích</label>
                  <input
                    className="ops-input"
                    value={editCaption}
                    onChange={(e) => setEditCaption(e.target.value)}
                    required
                  />
                </div>
                <div className="ops-grid-2">
                  <div className="ops-field">
                    <label className="ops-label">Danh mục</label>
                    <select
                      className="ops-select"
                      value={editCategory}
                      onChange={(e) => setEditCategory(e.target.value as MediaRow["category"])}
                    >
                      {Object.entries(CATEGORY_LABELS).map(([value, label]) => (
                        <option key={value} value={value}>
                          {label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="ops-field">
                    <label className="ops-label">Thứ tự hiển thị</label>
                    <input
                      type="number"
                      min={0}
                      max={9999}
                      className="ops-input"
                      value={editOrder}
                      onChange={(e) => setEditOrder(Number(e.target.value))}
                    />
                  </div>
                </div>
                <div className="ops-grid-2">
                  <div className="ops-field">
                    <label className="ops-label">Giấy phép</label>
                    <input
                      className="ops-input"
                      value={editLicense}
                      onChange={(e) => setEditLicense(e.target.value)}
                      required
                    />
                  </div>
                  <div className="ops-field">
                    <label className="ops-label">Ghi công</label>
                    <input
                      className="ops-input"
                      value={editAttribution}
                      onChange={(e) => setEditAttribution(e.target.value)}
                      required
                    />
                  </div>
                </div>
                <div className="ops-field">
                  <label className="ops-label">Nguồn tham chiếu</label>
                  <input
                    className="ops-input"
                    value={editSourceRef}
                    onChange={(e) => setEditSourceRef(e.target.value)}
                  />
                </div>
                <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13 }}>
                  <input
                    type="checkbox"
                    checked={editRep}
                    onChange={(e) => setEditRep(e.target.checked)}
                  />
                  Ảnh đại diện của đối tượng này
                </label>
                <div className="ops-actions-row">
                  <button type="submit" disabled={busy} className="ops-btn ops-btn-primary ops-btn-sm">
                    Lưu thông tin
                  </button>
                  {selected.status === "draft" && (
                    <button
                      type="button"
                      className="ops-btn ops-btn-secondary ops-btn-sm"
                      onClick={() => void transition(selected.id, "submit", selected.revision_no)}
                    >
                      Gửi duyệt
                    </button>
                  )}
                  {canPublish && selected.status === "in_review" && (
                    <button
                      type="button"
                      className="ops-btn ops-btn-primary ops-btn-sm"
                      onClick={() => void transition(selected.id, "approve", selected.revision_no)}
                    >
                      Phê duyệt
                    </button>
                  )}
                  {canPublish &&
                    (selected.status === "approved" || selected.status === "withdrawn") && (
                      <button
                        type="button"
                        className="ops-btn ops-btn-primary ops-btn-sm"
                        onClick={() => void transition(selected.id, "publish", selected.revision_no)}
                      >
                        Xuất bản
                      </button>
                    )}
                  {canPublish && selected.status === "published" && (
                    <button
                      type="button"
                      className="ops-btn ops-btn-secondary ops-btn-sm"
                      onClick={() =>
                        void transition(selected.id, "withdraw", selected.revision_no)
                      }
                    >
                      Gỡ hiển thị
                    </button>
                  )}
                </div>
              </form>

              {selected.revisions && selected.revisions.length > 0 ? (
                <div style={{ borderTop: "1px solid #dfd8cb", paddingTop: 10 }}>
                  <strong style={{ fontSize: 12, textTransform: "uppercase", letterSpacing: "0.08em" }}>
                    Lịch sử thay đổi ({selected.revisions.length})
                  </strong>
                  <ul
                    style={{
                      margin: "8px 0 0",
                      padding: 0,
                      listStyle: "none",
                      display: "flex",
                      flexDirection: "column",
                      gap: 6,
                      fontSize: 12,
                    }}
                  >
                    {selected.revisions.slice(0, 8).map((rev) => (
                      <li key={rev.id} style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                        <span>
                          <strong>{REVISION_EVENT_LABELS[rev.event_type] ?? "Thay đổi khác"}</strong> · v{rev.version_no} (
                          {providerLabel(rev.storage_provider)})
                          {rev.notes ? ` — ${rev.notes}` : ""}
                        </span>
                        <span className="ops-kpi-meta">{formatAdminDate(rev.created_at)}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

export default function AdminMediaPage() {
  return (
    <AdminShell
      title={ADMIN_PAGE_TITLES["/admin/media"]}
      subtitle="Tải ảnh lên, gắn với điểm đến và dịch vụ, duyệt rồi xuất bản hoặc gỡ hiển thị."
      requiredPermissions={["media.manage"]}
    >
      <MediaWorkspace />
    </AdminShell>
  );
}
