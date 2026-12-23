"use client";

import Image from "next/image";
import Link from "next/link";
import { useMemo, useReducer, useRef, type Dispatch, type RefObject } from "react";

import "@/components/concierge/concierge-atelier.css";
import { AtelierJourneyCanvas } from "@/components/concierge/atelier-journey-canvas";
import {
  ATELIER_QUESTIONS,
  atelierReducer,
  buildAtelierJourney,
  deriveInterpretation,
  initialAtelierState,
  REFINEMENT_OPTIONS,
  type AtelierAction,
} from "@/lib/concierge-atelier/engine";
import type { AtelierState } from "@/lib/concierge-atelier/types";

const PHASE_LABELS: Record<string, string> = {
  invitation: "Bắt đầu",
  discovery: "Bước 1 · Sở thích",
  interpretation: "Bước 2 · Xác nhận",
  reveal: "Bước 3 · Lịch trình",
  refinement: "Bước 4 · Điều chỉnh",
};

export interface ConciergeAtelierExperienceProps {
  variant?: "overlay" | "route";
  externalState?: AtelierState;
  externalDispatch?: Dispatch<AtelierAction>;
  onClose?: () => void;
  onNavigateAway?: () => void;
  titleId?: string;
  headingRef?: RefObject<HTMLHeadingElement | null>;
}

export function ConciergeAtelierExperience({
  variant = "route",
  externalState,
  externalDispatch,
  onClose,
  onNavigateAway,
  titleId,
  headingRef,
}: Readonly<ConciergeAtelierExperienceProps> = {}) {
  const [localState, localDispatch] = useReducer(atelierReducer, initialAtelierState);
  const state = externalState ?? localState;
  const dispatch = externalDispatch ?? localDispatch;
  const composerRef = useRef<HTMLTextAreaElement | null>(null);

  const isOverlay = variant === "overlay";

  const facts = useMemo(() => deriveInterpretation(state), [state]);
  const journey = useMemo(() => buildAtelierJourney(state), [state]);
  const intentionChoices = ATELIER_QUESTIONS[0]?.choices ?? [];
  const activeQuestion = ATELIER_QUESTIONS[state.stepIndex] ?? ATELIER_QUESTIONS[0];

  const isChoiceSelected = (key: string, id: string): boolean => {
    if (key === "intention") return state.answers.intention.includes(id);
    return state.answers[key as keyof typeof state.answers] === id;
  };

  const isRefinementActive = (id: string): boolean => {
    if (id === "slower-pace") return state.refinements.slowerPace;
    if (id === "lower-budget") return state.refinements.lowerBudget;
    if (id === "coffee-culture") return state.refinements.coffeeCulture;
    if (id === "group-four") return state.refinements.groupFour;
    return false;
  };

  const stageStepNum =
    state.phase === "discovery"
      ? 1
      : state.phase === "interpretation"
        ? 2
        : state.phase === "reveal"
          ? 3
          : state.phase === "refinement"
            ? 4
            : 0;

  const RootTag = isOverlay ? "div" : "main";
  const HeadingTag = isOverlay ? "h2" : "h1";

  return (
    <RootTag
      id={isOverlay ? undefined : "main-content"}
      className={`cxp04-root ${isOverlay ? "cxp04-root--overlay" : ""}`}
      data-cxp04-phase={state.phase}
      data-cxp04-variant={variant}
    >
      {/* Top Studio Header */}
      <header className="cxp04-topbar">
        <div className="cxp04-brand-group">
          {isOverlay ? (
            <span className="cxp04-brand">ADORA</span>
          ) : (
            <Link href="/" className="cxp04-brand" aria-label="ADORA — trở về trang chủ">
              ADORA
            </Link>
          )}
          <span className="cxp04-badge">Lịch trình mẫu</span>
        </div>
        <div className="cxp04-topbar-actions">
          {state.phase !== "invitation" ? (
            <button
              type="button"
              className="cxp04-top-link"
              onClick={() => dispatch({ type: "reset" })}
            >
              Bắt đầu lại
            </button>
          ) : null}
          {isOverlay ? (
            <>
              <Link
                href="/ai-planner"
                className="cxp04-top-link cxp04-hide-sm"
                onClick={() => onNavigateAway?.()}
              >
                Mở trang riêng ↗
              </Link>
              <button
                type="button"
                className="cxp04-close-btn"
                aria-label="Đóng Trợ lý ADORA"
                onClick={() => onClose?.()}
                data-cxp04-close-btn
              >
                Đóng ×
              </button>
            </>
          ) : (
            <Link href="/" className="cxp04-top-link">
              ← Trang chủ
            </Link>
          )}
        </div>
      </header>

      {/* STATE I — THE INVITATION */}
      {state.phase === "invitation" ? (
        <section className="cxp04-invitation" aria-label="Bắt đầu lập lịch trình">
          <div className="cxp04-invitation-bg" aria-hidden="true">
            <Image
              src="/images/cxp01/highland-world.jpg"
              alt=""
              fill
              priority={!isOverlay}
              sizes="100vw"
              style={{ objectFit: "cover", objectPosition: "center 45%" }}
            />
          </div>
          <div className="cxp04-invitation-scrim" aria-hidden="true" />

          <div className="cxp04-invitation-card">
            <span className="cxp04-eyebrow">Trợ lý ADORA</span>
            <HeadingTag
              id={titleId}
              ref={headingRef}
              tabIndex={isOverlay ? -1 : undefined}
              className="cxp04-invitation-title"
            >
              Lập lịch trình hợp nhịp đi của bạn.
            </HeadingTag>
            <p className="cxp04-invitation-lead">
              Trả lời vài câu ngắn để xem lịch trình và chi phí tham khảo.
            </p>

            <div className="cxp04-invitation-actions">
              <Link href="/ai-planner?mode=smart" className="cxp04-primary-btn"
                onClick={() => onNavigateAway?.()} data-smart-entry>
                Lập lịch từ địa điểm thật ↗
              </Link>
              <button
                type="button"
                className="cxp04-top-link"
                onClick={() => dispatch({ type: "start" })}
                data-cxp04-start-btn
              >
                Xem lịch trình mẫu →
              </button>
              <Link href="/ai-planner?mode=reference" className="cxp04-top-link"
                onClick={() => onNavigateAway?.()} data-reference-entry>
                Lập kế hoạch tham chiếu ↗
              </Link>
            </div>

            <div className="cxp04-preset-wrap">
              <div className="cxp04-preset-heading">
                Hoặc chọn một cảm hứng:
              </div>
              <div className="cxp04-preset-row">
                {intentionChoices.map((c) => (
                  <button
                    key={c.id}
                    type="button"
                    className="cxp04-preset-chip"
                    onClick={() => dispatch({ type: "start", presetIntention: c.id })}
                  >
                    {c.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="cxp04-invitation-pillars">
              <div>
                <div className="cxp04-pillar-title">01 · Từng bước ngắn</div>
                <p className="cxp04-pillar-text">
                  Câu hỏi thay đổi theo mục đích chuyến đi; bạn có thể bỏ qua hoặc sửa.
                </p>
              </div>
              <div>
                <div className="cxp04-pillar-title">02 · Riêng tư</div>
                <p className="cxp04-pillar-text">
                  Không hỏi tuổi, giới tính hay thông tin nhạy cảm. Câu trả lời chỉ giữ trong phiên này.
                </p>
              </div>
              <div>
                <div className="cxp04-pillar-title">03 · Chi phí rõ ràng</div>
                <p className="cxp04-pillar-text">
                  Từng khoản bằng VND, kèm giả định và phần chưa bao gồm.
                </p>
              </div>
            </div>

            <p className="cxp04-disclosure-inline">
              <strong>Lưu ý:</strong> Lịch trình mẫu Đà Lạt do ADORA biên soạn; chi phí tham khảo, chưa gồm đặt chỗ.
            </p>
          </div>
        </section>
      ) : (
        <>
          {/* Mobile Tab Switcher (Conversation <-> Journey Canvas) */}
          <div className="cxp04-mobile-switcher" role="tablist" aria-label="Chuyển đổi góc nhìn">
            <button
              type="button"
              role="tab"
              aria-selected={state.mobileView === "conversation"}
              className="cxp04-mobile-tab"
              onClick={() => dispatch({ type: "set_mobile_view", view: "conversation" })}
            >
              Trò chuyện
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={state.mobileView === "canvas"}
              className="cxp04-mobile-tab"
              onClick={() => dispatch({ type: "set_mobile_view", view: "canvas" })}
            >
              {state.phase === "reveal" || state.phase === "refinement"
                ? `Hành trình (${journey.durationDays} ngày)`
                : "Tóm tắt"}
            </button>
          </div>

          <div className="cxp04-workspace" data-mobile-view={state.mobileView}>
            {/* Left Column: Conversational Atelier */}
            <section className="cxp04-dialogue-col" aria-label="Trò chuyện lập lịch trình">
              <div className="cxp04-stage-strip">
                <HeadingTag
                  id={titleId}
                  ref={headingRef}
                  tabIndex={isOverlay ? -1 : undefined}
                  className="sr-only"
                >
                  Trợ lý ADORA
                </HeadingTag>
                <span>{PHASE_LABELS[state.phase]}</span>
                <div className="cxp04-stage-dots" aria-hidden="true">
                  {[1, 2, 3, 4].map((dot) => (
                    <span
                      key={dot}
                      className="cxp04-stage-dot"
                      data-active={stageStepNum === dot}
                      data-done={stageStepNum > dot}
                    />
                  ))}
                </div>
              </div>

              <div className="cxp04-dialogue-scroll">
                <div
                  className="cxp04-thread"
                  role="log"
                  aria-label="Lịch sử trò chuyện"
                  aria-live="polite"
                  aria-relevant="additions text"
                >
                  {state.messages.map((msg) => (
                    <article
                      key={msg.id}
                      className="cxp04-msg"
                      data-role={msg.role}
                      data-provenance={msg.provenance}
                    >
                      <p className="cxp04-msg-eyebrow">{msg.eyebrow}</p>
                      <p>{msg.text}</p>
                    </article>
                  ))}
                </div>

                {/* State II: Active Guided Discovery Card */}
                {state.phase === "discovery" && activeQuestion ? (
                  <div className="cxp04-question-card" data-cxp04-question={activeQuestion.key}>
                    <span className="cxp04-eyebrow" style={{ color: "#586c65" }}>
                      {state.editingKey ? `Chỉnh sửa · ${activeQuestion.eyebrow}` : activeQuestion.eyebrow}
                    </span>
                    <h2 className="cxp04-question-title">{activeQuestion.title}</h2>
                    <p className="cxp04-question-hint">{activeQuestion.hint}</p>

                    <div className="cxp04-choice-grid">
                      {activeQuestion.choices.map((choice) => (
                        <button
                          key={choice.id}
                          type="button"
                          className="cxp04-choice-btn"
                          aria-pressed={isChoiceSelected(activeQuestion.key, choice.id)}
                          onClick={() =>
                            dispatch({
                              type: "select_choice",
                              key: activeQuestion.key,
                              value: choice.id,
                            })
                          }
                        >
                          <span className="cxp04-choice-label">{choice.label}</span>
                          {choice.detail ? (
                            <span className="cxp04-choice-detail">{choice.detail}</span>
                          ) : null}
                        </button>
                      ))}
                    </div>

                    {state.error ? (
                      <p className="cxp04-error" role="alert">
                        {state.error}
                      </p>
                    ) : null}

                    <div className="cxp04-question-actions">
                      <button
                        type="button"
                        className="cxp04-dark-btn"
                        onClick={() => dispatch({ type: "next_step" })}
                        data-cxp04-next-btn
                      >
                        {state.editingKey ? "Lưu thay đổi" : "Tiếp tục →"}
                      </button>
                      <button
                        type="button"
                        className="cxp04-ghost-btn"
                        onClick={() => dispatch({ type: "skip_step" })}
                      >
                        {activeQuestion.optional ? "Bỏ qua mục tùy chọn" : "Bỏ qua"}
                      </button>
                      {!state.editingKey ? (
                        <button
                          type="button"
                          className="cxp04-ghost-btn"
                          onClick={() => dispatch({ type: "go_interpretation" })}
                        >
                          Xem tóm tắt ngay
                        </button>
                      ) : null}
                    </div>
                  </div>
                ) : null}

                {/* State III: Prompt to review & reveal on mobile or desktop */}
                {state.phase === "interpretation" ? (
                  <div className="cxp04-question-card">
                    <span className="cxp04-eyebrow" style={{ color: "#586c65" }}>
                      Sẵn sàng xem lịch trình
                    </span>
                    <h2 className="cxp04-question-title">
                      Kiểm tra lại lựa chọn của bạn.
                    </h2>
                    <p className="cxp04-question-hint">
                      Bấm “Xác nhận” hoặc “Sửa” ở bảng Tóm tắt trước khi xem lịch trình và chi phí.
                    </p>
                    <div className="cxp04-question-actions">
                      <button
                        type="button"
                        className="cxp04-dark-btn"
                        onClick={() => dispatch({ type: "reveal_journey" })}
                      >
                        Mở bản phác thảo hành trình →
                      </button>
                      <button
                        type="button"
                        className="cxp04-ghost-btn"
                        onClick={() => dispatch({ type: "set_mobile_view", view: "canvas" })}
                      >
                        Kiểm tra bảng tóm tắt
                      </button>
                    </div>
                  </div>
                ) : null}

                {/* State IV & V: Collaborative Refinement Box */}
                {state.phase === "reveal" || state.phase === "refinement" ? (
                  <div className="cxp04-refinement-box" aria-label="Điều chỉnh hành trình">
                    <span className="cxp04-eyebrow" style={{ color: "#586c65" }}>
                      Điều chỉnh
                    </span>
                    <p className="cxp04-question-hint" style={{ marginTop: "0.4rem" }}>
                      Đổi nhịp đi, ngân sách, số ngày hoặc số khách — lịch trình và chi phí cập nhật ngay.
                    </p>
                    <div className="cxp04-refinement-chips">
                      {REFINEMENT_OPTIONS.map((opt) => (
                        <button
                          key={opt.id}
                          type="button"
                          className="cxp04-refine-chip"
                          aria-pressed={isRefinementActive(opt.id)}
                          onClick={() => dispatch({ type: "apply_refinement", kind: opt.id })}
                        >
                          {opt.label}
                        </button>
                      ))}
                    </div>
                  </div>
                ) : null}
              </div>

              {/* Sticky Natural-Language Composer */}
              <form
                className="cxp04-composer"
                onSubmit={(e) => {
                  e.preventDefault();
                  dispatch({ type: "submit_text", text: state.draft });
                }}
              >
                <label htmlFor="cxp04-composer-input" className="cxp04-composer-label">
                  Ghi chú hoặc yêu cầu thêm
                </label>
                <div className="cxp04-composer-row">
                  <textarea
                    id="cxp04-composer-input"
                    ref={composerRef}
                    rows={2}
                    maxLength={1000}
                    value={state.draft}
                    placeholder="Ví dụ: “Đi chậm hơn một chút”…"
                    onChange={(e) => dispatch({ type: "draft", value: e.target.value })}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                        e.preventDefault();
                        dispatch({ type: "submit_text", text: state.draft });
                      }
                    }}
                  />
                  <button type="submit" className="cxp04-dark-btn" aria-label="Gửi ghi chú">
                    Gửi ↗
                  </button>
                </div>
                <p className="cxp04-composer-note">
                  Enter để gửi · Shift+Enter xuống dòng. Yêu cầu khác được lưu làm ghi chú.
                </p>
              </form>
            </section>

            {/* Right Column: Living Journey Canvas */}
            <AtelierJourneyCanvas
              phase={state.phase}
              facts={facts}
              freeNotes={state.freeNotes}
              journey={journey}
              activeDay={state.activeDay}
              onSelectDay={(day) => dispatch({ type: "set_day", day })}
              onEditPreference={(key) => dispatch({ type: "edit_preference", key })}
              onConfirmInference={(key) => dispatch({ type: "confirm_inference", key })}
              onRevealJourney={() => dispatch({ type: "reveal_journey" })}
              onNavigateLink={onNavigateAway}
            />
          </div>
        </>
      )}
    </RootTag>
  );
}
