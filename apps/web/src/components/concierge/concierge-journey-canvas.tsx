"use client";

import Image from "next/image";
import Link from "next/link";
import { useState } from "react";

import { buildAuthHref } from "@/lib/account-client";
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
import { placeLabel } from "@/lib/regions";
import { travelDate } from "@/lib/travel-presentation";
import { ticketHeadline } from "@/lib/visiting-info";

export interface ConciergeJourneyCanvasProps {
  conversation: ConciergeConversation | null;
  canvas: JourneyCanvasState;
  customer: Customer | null;
  authBusy: boolean;
  authMessage: string;
  onAuthSubmit?: (action: "login" | "register", email: string, password: string, displayName?: string) => Promise<void>;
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

export function ConciergeJourneyCanvas({
  conversation,
  canvas,
  customer,
  authBusy,
  authMessage,
  onLogout,
  onAttachConversation,
  onSaveJourney,
  onQuickPrompt,
  onNavigateAway,
}: Readonly<ConciergeJourneyCanvasProps>) {
  const [saveTitle, setSaveTitle] = useState("");
  const [confirmSave, setConfirmSave] = useState(false);
  const [saveStatus, setSaveStatus] = useState("");
  const [savedJourneyId, setSavedJourneyId] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const prefs = canvas.preferences;
  const refusedBothModes = prefs.avoid_flight && prefs.preferred_transport_mode === "local";
  const updated = new Set(canvas.updated_sections);
  const effectiveTitle = saveTitle || canvas.save_preview?.suggested_title || "Hành trình mới";
  const heroCluster = prefs.destination_cluster ?? canvas.selected_destination?.cluster;
  const heroTitle =
    canvas.selected_destination?.name ??
    prefs.destination_name ??
    (prefs.requested_unsupported_destination
      ? `Khám phá ${prefs.requested_unsupported_destination}`
      : "Hành trình của bạn");
  const heroSubtitle =
    canvas.selected_destination?.story ??
    "Sở thích, phương tiện và điểm dừng sẽ cập nhật tại đây khi bạn trò chuyện.";

  const handoffReturnPath =
    canvas.composition && conversation ? `/journey/${conversation.id}` : "/ai-planner";
  const loginHandoffHref = buildAuthHref("/login", {
    returnTo: handoffReturnPath,
    handoff: "attach",
  });
  const registerHandoffHref = buildAuthHref("/register", {
    returnTo: handoffReturnPath,
    handoff: "attach",
  });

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

  const heroImage = destinationHeroImage(heroCluster);

  return (
    <aside
      className="v2-canvas-col"
      aria-label="Bảng hành trình"
      data-v2-journey-canvas
    >
      {/* Editorial Destination Hero */}
      <div className="v2-canvas-hero" data-updated={updated.has("destination")}>
        {heroImage ? (
          <Image
            src={heroImage}
            alt=""
            fill
            sizes="(max-width: 1024px) 100vw, 45vw"
            style={{ objectFit: "cover" }}
          />
        ) : null}
        <div className="v2-canvas-hero-scrim" aria-hidden="true" />
        <div className="v2-canvas-hero-inner">
          <span className="v2-canvas-eyebrow">
            {canvas.composition
              ? `Lịch trình gợi ý · ${canvas.composition.days.reduce((n, d) => n + d.visits.length, 0)} điểm dừng`
              : "Bản nháp hành trình"}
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
          <strong>Phạm vi lịch trình:</strong> {canvas.planning_coverage_note}
        </div>
      ) : null}

      {/* Validated Trip Brief */}
      <section
        className="v2-section"
        aria-label="Thông tin chuyến đi"
        data-v2-canvas-preferences
        data-updated={updated.has("preferences") || updated.has("destination")}
      >
        <div className="v2-section-head">
          <h3>Thông tin chuyến đi</h3>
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
              {refusedBothModes
                ? "Không máy bay, không xe khách"
                : prefs.avoid_flight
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
            <span className="v2-brief-label">MÔ PHỎNG — KHÔNG PHẢI VÉ THẬT</span>
          </div>
          {refusedBothModes && !canvas.selected_transport ? (
            <p className="v2-canvas-note" data-v2-transport-refused>
              Bạn không đi máy bay và xe khách nên ADORA chưa chọn phương tiện. Nhắn ADORA nếu bạn
              muốn xem lại một trong hai, tự thu xếp di chuyển hoặc đổi điểm đến.
            </p>
          ) : (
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
                      Thời gian đi: {formatMinutes(opt.estimated_minutes)} · Tổng ước tính:{" "}
                      {formatMinutes(opt.estimated_door_to_door_minutes)}
                    </span>
                  </div>
                  <span className="v2-transport-price">{formatVnd(opt.illustrative_fare_vnd)}</span>
                </button>
              );
            })}
          </div>
          )}
          {refusedBothModes && !canvas.selected_transport ? null : (
            <p className="v2-canvas-note">
              Giờ và giá vé là mô phỏng, không phải chỗ trống hay vé thật.
            </p>
          )}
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
              {canvas.composition.status === "complete" ? "Đầy đủ" : "Phác thảo một phần"}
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
                      {placeLabel(day.area) ??
                        (day.area === "unresolved"
                          ? day.day === 1
                            ? "Ngày đến · chưa xếp hoạt động"
                            : "Ngày trống theo khung giờ"
                          : day.area)}
                    </h4>
                    {scheduleDay ? (
                      <span className="v2-day-date">{travelDate(scheduleDay.date)}</span>
                    ) : null}
                  </div>
                  {!day.visits.length ? (
                    <p className="v2-canvas-note">
                      {refusedBothModes && !canvas.selected_transport
                        ? "Sẽ xếp khi có giờ đến và giờ về."
                        : "Chưa có điểm phù hợp cho khung giờ này."}
                    </p>
                  ) : (
                    <ol className="v2-stop-list">
                      {day.visits.map((visit) => {
                        const slot = scheduleDay?.visits.find(
                          (s) => s.reference_id === visit.place.id,
                        );
                        const ticket = canvas.composition?.composition?.tickets?.stops.find(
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
                                  Ước tính {visit.estimated_visit_minutes} phút
                                  {ticket ? "" : " · giờ mở cửa & vé cần xác nhận"}
                                </p>
                                {ticket ? (
                                  <p className="v2-stop-meta" data-v2-stop-ticket={ticket.status}>
                                    Vé: {ticket.price_vi}
                                    {ticket.basis === "reported" ? " (tham khảo)" : ""} · Giờ:{" "}
                                    {ticket.hours_vi}
                                  </p>
                                ) : null}
                                {ticket?.hours_warning_vi ? (
                                  <p className="v2-stop-meta" style={{ color: "#e8cf97" }}>
                                    {ticket.hours_warning_vi}
                                  </p>
                                ) : null}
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
                              <summary>Nguồn thông tin</summary>
                              <p style={{ margin: "0.35rem 0 0" }}>
                                Tọa độ{" "}
                                {visit.place.latitude.toFixed(4)}, {visit.place.longitude.toFixed(4)} ·
                                Giấy phép dữ liệu: {visit.place.licenses.join(", ")}.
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
          aria-label="Ước tính chi phí"
          data-v2-canvas-budget
          data-updated={updated.has("budget")}
        >
          <div className="v2-section-head">
            <h3>Chi phí ước tính</h3>
            <span className="v2-brief-label">Tổng chi phí: chưa rõ</span>
          </div>
          <div className="v2-budget-rows">
            {canvas.budget_estimate.items.map((item) => (
              <div key={item.label} className="v2-budget-row">
                <span>
                  {item.label}
                  <small style={{ display: "block", opacity: 0.75 }}>{item.basis}</small>
                </span>
                <span>{formatVnd(item.amount_vnd)}</span>
              </div>
            ))}
          </div>
          <div className="v2-budget-total">
            <span>Tạm tính phần di chuyển mô phỏng</span>
            <span>{formatVnd(canvas.budget_estimate.estimated_transport_subtotal_vnd)}</span>
          </div>
          {canvas.composition?.composition?.tickets ? (
            <div className="v2-budget-total" data-v2-canvas-tickets>
              <span>Vé tham quan, tính riêng</span>
              <span>{ticketHeadline(canvas.composition.composition.tickets)}</span>
            </div>
          ) : null}
          <p className="v2-canvas-note">{canvas.budget_estimate.disclaimer}</p>
        </section>
      ) : null}

      {/* Unresolved Decisions */}
      {canvas.unresolved_decisions.length ? (
        <section className="v2-section" aria-label="Cần bạn quyết định">
          <div className="v2-section-head">
            <h3>Cần bạn quyết định</h3>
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
        aria-label="Lưu hành trình"
        data-v2-canvas-handoff
        data-updated={updated.has("handoff")}
      >
        <div className="v2-section-head">
          <h3>Lưu hành trình</h3>
          <span className="v2-brief-label">
            {customer ? customer.display_name : "Chưa đăng nhập"}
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
              Mở lịch trình →
            </Link>
          </div>
        ) : null}

        {!customer ? (
          <>
            <p className="v2-canvas-note" style={{ marginTop: 0 }}>
              Bản nháp được giữ trên trình duyệt này 7 ngày kể từ khi tạo. Đăng nhập để lưu lâu dài.
            </p>
            <div className="v2-action-row" style={{ marginTop: "0.75rem" }}>
              <Link
                href={loginHandoffHref}
                className="v2-canvas-cta"
                data-v2-open-auth
                onClick={() => onNavigateAway?.()}
              >
                Đăng nhập để lưu hành trình →
              </Link>
              <Link
                href={registerHandoffHref}
                className="v2-canvas-ghost"
                data-v2-open-register
                onClick={() => onNavigateAway?.()}
              >
                Tạo tài khoản
              </Link>
            </div>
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
                Gắn hội thoại vào tài khoản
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
                  Tôi xác nhận lưu bản nháp này vào tài khoản.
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
                    href="/account/journeys"
                    className="v2-canvas-ghost"
                    onClick={() => onNavigateAway?.()}
                  >
                    Hành trình đã lưu ↗
                  </Link>
                </div>
              </>
            ) : (
              <p className="v2-canvas-note" style={{ marginTop: 0 }}>
                Chọn một vùng có lịch trình theo ngày để lưu hành trình.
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
