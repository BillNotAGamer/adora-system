"use client";

import Image from "next/image";
import Link from "next/link";
import { useState, type FormEvent } from "react";

import {
  BUDGET_VI,
  INTEREST_VI,
  ORIGIN_VI,
  PACE_VI,
  destinationHeroImage,
  formatMinutes,
  formatVnd,
  type ConciergeConversation,
  type JourneyCanvasState,
} from "@/lib/concierge-v2";
import type { Customer } from "@/lib/customer-contract";
import { clock } from "@/lib/smart-travel";
import { travelDate } from "@/lib/travel-presentation";

export interface ConciergeJourneyCanvasProps {
  conversation: ConciergeConversation | null;
  canvas: JourneyCanvasState;
  customer: Customer | null;
  authBusy: boolean;
  authMessage: string;
  onAuthSubmit: (action: "login" | "register", email: string, password: string, displayName?: string) => Promise<void>;
  onLogout: () => Promise<void>;
  onAttachConversation: () => Promise<void>;
  onSaveJourney: (title: string) => Promise<{ journey_id: string } | null>;
  onQuickPrompt: (prompt: string) => void;
  onNavigateAway?: () => void;
}

const MODE_VI: Record<string, string> = {
  flight: "Máy bay (mô phỏng)",
  coach: "Xe khách (mô phỏng)",
  local: "Di chuyển nội vùng",
};

const AREA_VI: Record<string, string> = {
  hanoi: "Hà Nội",
  dalat: "Đà Lạt",
  danang: "Đà Nẵng",
  hoian: "Hội An",
};

export function ConciergeJourneyCanvas({
  conversation,
  canvas,
  customer,
  authBusy,
  authMessage,
  onAuthSubmit,
  onLogout,
  onAttachConversation,
  onSaveJourney,
  onQuickPrompt,
  onNavigateAway,
}: Readonly<ConciergeJourneyCanvasProps>) {
  const [showAuth, setShowAuth] = useState(false);
  const [registering, setRegistering] = useState(false);
  const [saveTitle, setSaveTitle] = useState("");
  const [confirmSave, setConfirmSave] = useState(false);
  const [saveStatus, setSaveStatus] = useState("");
  const [savedJourneyId, setSavedJourneyId] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const prefs = canvas.preferences;
  const updated = new Set(canvas.updated_sections);
  const effectiveTitle = saveTitle || canvas.save_preview?.suggested_title || "Hành trình ADORA của tôi";
  const heroCluster = prefs.destination_cluster ?? canvas.selected_destination?.cluster;
  const heroTitle =
    canvas.selected_destination?.name ??
    prefs.destination_name ??
    (prefs.requested_unsupported_destination
      ? `Khám phá ${prefs.requested_unsupported_destination}`
      : "Bảng Hành Trình Sống");
  const heroSubtitle =
    canvas.selected_destination?.story ??
    "Mọi sở thích, phương tiện và điểm dừng có nguồn sẽ tự động cập nhật tại đây theo cuộc trò chuyện của bạn.";

  const handleAuthForm = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const email = String(data.get("email") ?? "").trim();
    const password = String(data.get("password") ?? "");
    const displayName = String(data.get("display_name") ?? "").trim();
    await onAuthSubmit(registering ? "register" : "login", email, password, displayName);
    form.reset();
    if (registering) setRegistering(false);
  };

  const handleSave = async () => {
    if (!confirmSave || !canvas.can_save_journey || !customer) return;
    setSaving(true);
    setSaveStatus("");
    try {
      const saved = await onSaveJourney(effectiveTitle);
      if (saved) {
        setSavedJourneyId(saved.journey_id);
        setConfirmSave(false);
        setSaveStatus("Đã lưu hành trình vào tài khoản của bạn. Không tạo đơn hay thu tiền tự động.");
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <aside
      className="v2-canvas-col"
      aria-label="Bảng Hành Trình Sống"
      data-v2-journey-canvas
    >
      {/* Editorial Destination Hero */}
      <div className="v2-canvas-hero" data-updated={updated.has("destination")}>
        <Image
          src={destinationHeroImage(heroCluster)}
          alt=""
          fill
          sizes="(max-width: 1024px) 100vw, 45vw"
          style={{ objectFit: "cover" }}
        />
        <div className="v2-canvas-hero-scrim" aria-hidden="true" />
        <div className="v2-canvas-hero-inner">
          <span className="v2-canvas-eyebrow">
            {canvas.composition
              ? `Hành trình đã ghép · ${canvas.composition.days.reduce((n, d) => n + d.visits.length, 0)} điểm có nguồn`
              : "ADORA · Live Journey Canvas"}
          </span>
          <h3 className="v2-canvas-title" data-v2-canvas-destination>
            {heroTitle}
          </h3>
          <p className="v2-canvas-sub">{heroSubtitle}</p>
        </div>
      </div>

      {/* Planning Coverage Honesty Notice (Scenario C) */}
      {canvas.planning_coverage_note ? (
        <div
          className="v2-notice-amber"
          role="status"
          data-v2-coverage-note
          data-updated={updated.has("coverage")}
        >
          <strong>Giới hạn độ phủ lập kế hoạch:</strong> {canvas.planning_coverage_note}
        </div>
      ) : null}

      {/* Validated Trip Brief */}
      <section
        className="v2-section"
        aria-label="Tiêu chí chuyến đi"
        data-v2-canvas-preferences
        data-updated={updated.has("preferences") || updated.has("destination")}
      >
        <div className="v2-section-head">
          <h3>Tiêu chí đã ghi nhận</h3>
          {conversation ? (
            <span className="v2-brief-label">Phiên bản #{conversation.revision}</span>
          ) : null}
        </div>
        <div className="v2-brief-grid">
          <div className="v2-brief-item">
            <span className="v2-brief-label">Điểm đến</span>
            <span className="v2-brief-value">{prefs.destination_name ?? "Đang khám phá"}</span>
          </div>
          <div className="v2-brief-item">
            <span className="v2-brief-label">Xuất phát</span>
            <span className="v2-brief-value">
              {prefs.origin ? ORIGIN_VI[prefs.origin] : "Chưa chọn"}
            </span>
          </div>
          <div className="v2-brief-item">
            <span className="v2-brief-label">Thời lượng & ngày</span>
            <span className="v2-brief-value" data-v2-canvas-days>
              {prefs.days ? `${prefs.days} ngày` : "Chưa chọn"}
              {canvas.composition?.composition?.request.start_date
                ? ` · từ ${travelDate(canvas.composition.composition.request.start_date)}`
                : ""}
            </span>
          </div>
          <div className="v2-brief-item">
            <span className="v2-brief-label">Số khách & nhịp đi</span>
            <span className="v2-brief-value" data-v2-canvas-pace>
              {prefs.travelers ? `${prefs.travelers} khách` : "2 khách (mặc định)"} ·{" "}
              {prefs.pace ? PACE_VI[prefs.pace] : "Cân bằng"}
            </span>
          </div>
          <div className="v2-brief-item">
            <span className="v2-brief-label">Ngân sách ưu tiên</span>
            <span className="v2-brief-value">
              {prefs.budget ? BUDGET_VI[prefs.budget] : "Cân bằng"}
            </span>
          </div>
          <div className="v2-brief-item">
            <span className="v2-brief-label">Di chuyển</span>
            <span className="v2-brief-value">
              {prefs.avoid_flight
                ? "Tránh máy bay · ưu tiên đường bộ"
                : prefs.preferred_transport_mode
                  ? MODE_VI[prefs.preferred_transport_mode]
                  : "Linh hoạt"}
            </span>
          </div>
        </div>
        {prefs.interests.length ? (
          <div className="v2-tag-row" aria-label="Sở thích du lịch">
            {prefs.interests.map((tag) => (
              <span key={tag} className="v2-tag">
                {INTEREST_VI[tag] ?? tag}
              </span>
            ))}
          </div>
        ) : null}
      </section>

      {/* Modeled Transport Options */}
      {canvas.transport_options.length ? (
        <section
          className="v2-section"
          aria-label="Phương án di chuyển mô phỏng"
          data-v2-canvas-transport
          data-updated={updated.has("transport")}
        >
          <div className="v2-section-head">
            <h3>Phương tiện khứ hồi (Mô phỏng)</h3>
            <span className="v2-brief-label">DEMO — NOT VALID FOR TRAVEL</span>
          </div>
          <div className="v2-transport-list">
            {canvas.transport_options.map((opt) => {
              const isSelected = canvas.selected_transport?.id === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  className="v2-transport-card"
                  data-selected={isSelected}
                  data-v2-transport-mode={opt.mode}
                  onClick={() =>
                    onQuickPrompt(
                      opt.mode === "coach"
                        ? "Đổi sang xe khách."
                        : opt.mode === "flight"
                          ? "Đổi sang máy bay."
                          : "Giữ phương án di chuyển nội vùng.",
                    )
                  }
                >
                  <div className="v2-transport-main">
                    <span className="v2-transport-title">
                      {MODE_VI[opt.mode] ?? opt.mode} · {opt.carrier}
                    </span>
                    <span className="v2-transport-sub">
                      Thời gian chặng: {formatMinutes(opt.estimated_minutes)} · Tổng cửa-tới-cửa:{" "}
                      {formatMinutes(opt.estimated_door_to_door_minutes)}
                    </span>
                  </div>
                  <span className="v2-transport-price">{formatVnd(opt.illustrative_fare_vnd)}</span>
                </button>
              );
            })}
          </div>
          <p className="v2-canvas-note">
            Lịch trình và giá vé di chuyển là dữ liệu mô phỏng nội bộ để hình dung thời gian; không phải chỗ trống hay vé thật.
          </p>
          {canvas.trip_span?.has_overnight_return && canvas.trip_span.return_semantics_note_vi ? (
            <p className="v2-canvas-note" style={{ color: "#e8cf97", marginTop: "0.45rem" }}>
              {canvas.trip_span.return_semantics_note_vi}
            </p>
          ) : null}
        </section>
      ) : null}

      {/* Accommodation-Area Guidance */}
      {canvas.accommodation_area ? (
        <section
          className="v2-section"
          aria-label="Gợi ý khu vực lưu trú"
          data-updated={updated.has("accommodation")}
        >
          <div className="v2-section-head">
            <h3>Khu vực lưu trú gợi ý</h3>
            <span className="v2-brief-label">Chưa gồm giá phòng</span>
          </div>
          <p className="v2-brief-value" style={{ margin: 0 }}>
            {canvas.accommodation_area.label}
          </p>
        </section>
      ) : null}

      {/* Daily Itinerary Preview */}
      {canvas.composition ? (
        <section
          className="v2-section"
          aria-label="Lịch trình theo ngày"
          data-v2-canvas-itinerary
          data-updated={updated.has("itinerary")}
        >
          <div className="v2-section-head">
            <h3>Lịch trình theo ngày</h3>
            <span className="v2-brief-label">
              {canvas.composition.status === "complete" ? "Đủ khung dự kiến" : "Phác thảo một phần"}
            </span>
          </div>
          <div className="v2-day-list">
            {canvas.composition.days.map((day) => {
              const scheduleDay = canvas.composition?.composition?.days[day.day - 1];
              return (
                <article key={day.day} className="v2-day-card" data-v2-day={day.day}>
                  <div className="v2-day-header">
                    <h4>
                      Ngày {String(day.day).padStart(2, "0")} ·{" "}
                      {AREA_VI[day.area] ??
                        (day.area === "unresolved"
                          ? day.day === 1
                            ? "Ngày đến — chưa bố trí hoạt động tham quan"
                            : "Ngày trống theo khung giờ"
                          : day.area)}
                    </h4>
                    {scheduleDay ? (
                      <span className="v2-day-date">{travelDate(scheduleDay.date)}</span>
                    ) : null}
                  </div>
                  {!day.visits.length ? (
                    <p className="v2-canvas-note">
                      Để trống khoảng thời gian này vì chưa đủ tham chiếu phù hợp — không tự thêm địa điểm giả.
                    </p>
                  ) : (
                    <ol className="v2-stop-list">
                      {day.visits.map((visit) => {
                        const slot = scheduleDay?.visits.find(
                          (s) => s.reference_id === visit.place.id,
                        );
                        return (
                          <li
                            key={visit.place.id}
                            className="v2-stop-item"
                            data-v2-stop-id={visit.place.id}
                          >
                            <div className="v2-stop-top">
                              <div>
                                <div className="v2-stop-name">{visit.place.name}</div>
                                <p className="v2-stop-meta">
                                  {slot ? `${clock(slot.start_minute)}–${clock(slot.end_minute)} · ` : ""}
                                  Ước tính {visit.estimated_visit_minutes} phút · giờ mở cửa & vé cần xác nhận
                                </p>
                              </div>
                              <button
                                type="button"
                                className="v2-stop-remove"
                                onClick={() =>
                                  onQuickPrompt(`Bỏ một hoạt động ngày thứ ${day.day}.`)
                                }
                              >
                                Bỏ điểm
                              </button>
                            </div>
                            <details className="v2-stop-source">
                              <summary>Nguồn đối chiếu ({visit.place.quality})</summary>
                              <p style={{ margin: "0.35rem 0 0" }}>
                                Mã nguồn: <code>{visit.place.id}</code> · Toạ độ{" "}
                                {visit.place.latitude.toFixed(4)}, {visit.place.longitude.toFixed(4)} ·
                                Giấy phép: {visit.place.licenses.join(", ")}.
                              </p>
                            </details>
                          </li>
                        );
                      })}
                    </ol>
                  )}
                </article>
              );
            })}
          </div>
        </section>
      ) : null}

      {/* Illustrative Budget Breakdown */}
      {canvas.budget_estimate ? (
        <section
          className="v2-section"
          aria-label="Ước tính di chuyển minh hoạ"
          data-v2-canvas-budget
          data-updated={updated.has("budget")}
        >
          <div className="v2-section-head">
            <h3>Tạm tính di chuyển (VND)</h3>
            <span className="v2-brief-label">Tổng chuyến đi: Chưa biết</span>
          </div>
          <div className="v2-budget-rows">
            {canvas.budget_estimate.items.map((item) => (
              <div key={item.label} className="v2-budget-row">
                <span>{item.label}</span>
                <span>{formatVnd(item.amount_vnd)}</span>
              </div>
            ))}
          </div>
          <div className="v2-budget-total">
            <span>Tạm tính phần di chuyển mô phỏng</span>
            <span>{formatVnd(canvas.budget_estimate.estimated_transport_subtotal_vnd)}</span>
          </div>
          <p className="v2-canvas-note">{canvas.budget_estimate.disclaimer}</p>
        </section>
      ) : null}

      {/* Unresolved Decisions */}
      {canvas.unresolved_decisions.length ? (
        <section className="v2-section" aria-label="Quyết định còn mở">
          <div className="v2-section-head">
            <h3>Điều còn để mở</h3>
          </div>
          <ul className="v2-unresolved-list">
            {canvas.unresolved_decisions.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </section>
      ) : null}

      {/* Account Continuity, Attach & Save Journey Handoff */}
      <section
        className="v2-section"
        aria-label="Lưu hành trình và tài khoản"
        data-v2-canvas-handoff
        data-updated={updated.has("handoff")}
      >
        <div className="v2-section-head">
          <h3>Lưu hành trình & Tiếp tục</h3>
          <span className="v2-brief-label">
            {customer ? customer.display_name : "Phiên ẩn danh"}
          </span>
        </div>

        {canvas.composition && conversation ? (
          <div className="v2-action-row" style={{ marginBottom: "0.85rem" }}>
            <Link
              href={`/journey/${conversation.id}`}
              className="v2-canvas-cta"
              data-v2-open-workspace
              onClick={() => onNavigateAway?.()}
            >
              Mở Không gian Hành trình →
            </Link>
          </div>
        ) : null}

        {!customer ? (
          <>
            <p className="v2-canvas-note" style={{ marginTop: 0 }}>
              Bạn đang trò chuyện ẩn danh (tự động lưu trong phiên trình duyệt tối đa 7 ngày). Đăng nhập để gắn hội thoại này vào tài khoản và lưu hành trình.
            </p>
            {!showAuth ? (
              <div className="v2-action-row" style={{ marginTop: "0.75rem" }}>
                <button
                  type="button"
                  className="v2-canvas-cta"
                  data-v2-open-auth
                  onClick={() => setShowAuth(true)}
                >
                  Đăng nhập / Tạo tài khoản để lưu
                </button>
              </div>
            ) : (
              <form className="v2-handoff-form" style={{ marginTop: "0.75rem" }} onSubmit={handleAuthForm} data-v2-auth-form>
                <label>
                  Email
                  <input name="email" type="email" required autoComplete="username" maxLength={254} />
                </label>
                {registering ? (
                  <label>
                    Tên hiển thị
                    <input name="display_name" type="text" required autoComplete="nickname" maxLength={120} />
                  </label>
                ) : null}
                <label>
                  Mật khẩu
                  <input
                    name="password"
                    type="password"
                    required
                    minLength={registering ? 12 : 1}
                    maxLength={128}
                    autoComplete={registering ? "new-password" : "current-password"}
                  />
                </label>
                <div className="v2-action-row">
                  <button type="submit" className="v2-canvas-cta" disabled={authBusy} data-v2-auth-submit>
                    {registering ? "Tạo tài khoản" : "Đăng nhập"}
                  </button>
                  <button
                    type="button"
                    className="v2-canvas-ghost"
                    disabled={authBusy}
                    data-v2-auth-toggle
                    onClick={() => setRegistering((v) => !v)}
                  >
                    {registering ? "Đã có tài khoản?" : "Tạo tài khoản mới"}
                  </button>
                </div>
              </form>
            )}
          </>
        ) : (
          <div className="v2-handoff-form">
            <div className="v2-action-row" style={{ justifyContent: "space-between" }}>
              <span className="v2-brief-value" data-v2-signed-in-email>
                {customer.email}
              </span>
              <button type="button" className="v2-canvas-ghost" disabled={authBusy} onClick={onLogout}>
                Đăng xuất
              </button>
            </div>

            {conversation?.owner_scope === "anonymous" ? (
              <button
                type="button"
                className="v2-canvas-cta"
                disabled={authBusy}
                data-v2-attach-btn
                onClick={onAttachConversation}
              >
                Gắn hội thoại này vào tài khoản của tôi
              </button>
            ) : null}

            {canvas.can_save_journey ? (
              <>
                <label>
                  Tên hành trình để lưu
                  <input
                    type="text"
                    value={effectiveTitle}
                    maxLength={120}
                    onChange={(e) => {
                      setSaveTitle(e.target.value);
                      setConfirmSave(false);
                    }}
                    data-v2-save-title
                  />
                </label>
                <label className="v2-check-label">
                  <input
                    type="checkbox"
                    checked={confirmSave}
                    onChange={(e) => setConfirmSave(e.target.checked)}
                    data-v2-save-confirm
                  />
                  Tôi xác nhận lưu bản nháp đã kiểm chứng nguồn này vào tài khoản.
                </label>
                <div className="v2-action-row">
                  <button
                    type="button"
                    className="v2-canvas-cta"
                    disabled={saving || !confirmSave || !effectiveTitle.trim()}
                    data-v2-save-journey-btn
                    onClick={handleSave}
                  >
                    {saving ? "Đang lưu…" : "Lưu hành trình"}
                  </button>
                  <Link
                    href="/ai-planner?mode=smart#customer-journeys"
                    className="v2-canvas-ghost"
                    onClick={() => onNavigateAway?.()}
                  >
                    Mở Hành trình đã lưu & Thanh toán demo ↗
                  </Link>
                </div>
              </>
            ) : (
              <p className="v2-canvas-note" style={{ marginTop: 0 }}>
                Chọn một điểm đến hỗ trợ ghép lịch trình (Hà Nội, Đà Lạt hoặc Đà Nẵng – Hội An) để kích hoạt nút lưu hành trình.
              </p>
            )}
          </div>
        )}

        {authMessage ? (
          <p className="v2-status-msg" role="status" data-v2-auth-status>
            {authMessage}
          </p>
        ) : null}
        {saveStatus ? (
          <p className="v2-status-msg" role="status" data-v2-save-status data-saved-id={savedJourneyId ?? undefined}>
            {saveStatus}
          </p>
        ) : null}
      </section>
    </aside>
  );
}
