"use client";

import { ArrowUpRight, Bookmark, Clock, Pencil } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import "@/components/journey/v2-journey.css";
import { JourneyWorkspaceSkeleton } from "@/components/journey/personal-journey-workspace";
import { TicketCosts, TicketStopNote } from "@/components/journey/ticket-costs";
import { buildAuthHref, formatViDate } from "@/lib/account-client";
import { formatMinutes, formatVnd } from "@/lib/concierge-v2";
import type { Journey } from "@/lib/customer-contract";
import { customerFetch, readCustomerSession, responseMessage } from "@/lib/customer-session";
import { placeLabel, regionOf } from "@/lib/regions";
import { clock } from "@/lib/smart-travel";
import { travelDate, travelLegTime } from "@/lib/travel-presentation";

const MODE_VI: Record<string, string> = {
  flight: "Máy bay mô phỏng",
  coach: "Xe khách mô phỏng",
  local: "Di chuyển nội vùng",
};

const AIRPORT_VI: Record<string, string> = {
  SGN: "Sân bay Tân Sơn Nhất",
  HAN: "Sân bay Nội Bài",
  DAD: "Sân bay Đà Nẵng",
  DLI: "Sân bay Liên Khương",
};

type Problem = { kind: "signed-out" } | { kind: "missing" } | { kind: "error"; message: string };

/** Read-only view of a saved journey: exactly what was stored, whatever the catalogue does later. */
export function SavedJourneyView({ journeyId }: Readonly<{ journeyId: string }>) {
  const [journey, setJourney] = useState<Journey | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);

  const load = useCallback(async () => {
    setProblem(null);
    try {
      const session = await readCustomerSession();
      if (session.state === "unavailable") throw new Error();
      if (session.state === "guest") {
        setProblem({ kind: "signed-out" });
        return;
      }
      const resp = await customerFetch(
        `/api/customer?resource=journeys&id=${encodeURIComponent(journeyId)}`,
        {},
        session.user.id,
      );
      if (resp.status === 404 || resp.status === 422) {
        setProblem({ kind: "missing" });
      } else if (!resp.ok) {
        setProblem({
          kind: "error",
          message: await responseMessage(resp, "Chưa tải được hành trình này."),
        });
      } else {
        setJourney((await resp.json()) as Journey);
      }
    } catch {
      setProblem({ kind: "error", message: "Mất kết nối. Vui lòng kiểm tra mạng rồi thử lại." });
    }
  }, [journeyId]);

  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  if (problem) {
    return (
      <div className="v2j-container py-16">
        <div className="v2j-journal-cover" data-v2j-saved-problem={problem.kind}>
          <p className="v2j-eyebrow v2j-eyebrow--sage">Hành trình đã lưu</p>
          <h1 className="v2j-serif mt-3 text-4xl">
            {problem.kind === "signed-out"
              ? "Đăng nhập để xem hành trình này."
              : problem.kind === "missing"
                ? "Không tìm thấy hành trình này."
                : "Chưa mở được hành trình."}
          </h1>
          <p className="mt-3 text-sm leading-7 text-[var(--v2j-ink-muted)]">
            {problem.kind === "signed-out"
              ? "Hành trình đã lưu chỉ mở được trong tài khoản đã lưu nó."
              : problem.kind === "missing"
                ? "Hành trình có thể đã bị xóa hoặc thuộc tài khoản khác."
                : problem.message}
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            {problem.kind === "signed-out" ? (
              <Link
                href={buildAuthHref("/login", { returnTo: `/journey/saved/${journeyId}` })}
                className="v2j-btn-primary v2j-btn-sm"
              >
                Đăng nhập
              </Link>
            ) : problem.kind === "error" ? (
              <button type="button" className="v2j-btn-primary v2j-btn-sm" onClick={() => void load()}>
                Thử lại
              </button>
            ) : null}
            <Link href="/journey" className="v2j-btn-secondary v2j-btn-sm">
              Hành trình của tôi
            </Link>
          </div>
        </div>
      </div>
    );
  }

  if (!journey) return <JourneyWorkspaceSkeleton label="Đang mở hành trình đã lưu" />;

  const { result, request } = journey;
  const plan = result?.composition ?? null;
  const current = journey.source_status === "available";
  const legs = [
    { label: "Chiều đi", option: plan?.inbound ?? null },
    { label: "Chiều về", option: plan?.outbound ?? null },
  ].filter((leg) => leg.option !== null && leg.option.mode !== "local");
  const hubName = (id: string) => {
    const hub = plan?.hubs.find((item) => item.id === id);
    return AIRPORT_VI[hub?.code ?? ""] ?? hub?.name ?? id;
  };
  const localCost = plan?.local_legs.reduce((sum, leg) => sum + leg.illustrative_cost_vnd, 0) ?? 0;

  return (
    <article
      className="v2j-container py-12 sm:py-16"
      data-v2j-saved-journey={journey.id}
      data-v2j-saved-status={journey.source_status}
    >
      <header className="flex flex-wrap items-end justify-between gap-6 border-b border-[var(--v2j-hairline)] pb-8">
        <div className="min-w-0">
          <p className="v2j-eyebrow v2j-eyebrow--sage">
            <Bookmark className="mr-1.5 inline size-3.5" aria-hidden="true" />
            Hành trình đã lưu · #{journey.revision}
          </p>
          <h1 className="v2j-serif mt-3 text-[clamp(2rem,4.4vw,3.6rem)] leading-[1.02]">
            {journey.title}
          </h1>
          <p className="mt-3 text-sm leading-7 text-[var(--v2j-ink-muted)]">
            {regionOf(request.cluster)?.name ?? request.cluster} · {request.days} ngày ·{" "}
            {request.travelers} người
            {plan ? ` · Khởi hành ${travelDate(plan.request.start_date)}` : ""}
            {` · Lưu ngày ${formatViDate(journey.updated_at)}, giữ tới ${formatViDate(journey.retention_until)}`}
          </p>
        </div>
        <div className="flex flex-wrap gap-3">
          {journey.source_conversation_id ? (
            <Link
              href={`/journey/${journey.source_conversation_id}`}
              className="v2j-btn-secondary v2j-btn-sm"
              data-v2j-saved-edit
            >
              <Pencil className="size-3.5" aria-hidden="true" />
              Chỉnh lịch trình
            </Link>
          ) : null}
          {current ? (
            <Link
              href={`/checkout?journey=${journey.id}`}
              className="v2j-btn-gold v2j-btn-sm"
              data-v2j-saved-quote
            >
              Xem báo giá
              <ArrowUpRight className="size-4" aria-hidden="true" />
            </Link>
          ) : null}
        </div>
      </header>

      {!current ? (
        <div className="v2j-alert mt-6" role="note" data-v2j-saved-older-catalogue>
          Đây là bản bạn đã lưu. Danh mục điểm tham quan đã được cập nhật từ đó nên bản này chỉ để
          xem, chưa dùng để đặt mới.{" "}
          {journey.source_conversation_id ? (
            "Hãy mở “Chỉnh lịch trình” để cập nhật rồi lưu lại."
          ) : (
            <Link href={`/journey?destination=${request.cluster}`} className="underline">
              Tạo lịch trình mới cho nơi này
            </Link>
          )}
        </div>
      ) : null}

      {!result ? (
        <p className="mt-8 text-sm leading-7 text-[var(--v2j-ink-muted)]">
          Hành trình này được lưu trước khi ADORA giữ lại chi tiết từng ngày, nên hiện chỉ còn thông
          tin tổng quan ở trên.
        </p>
      ) : (
        <div className="v2j-ws-body">
          <div className="v2j-timeline">
            {result.days.map((day, index) => {
              const timed = plan?.days[index];
              return (
                <section key={day.day} className="v2j-journal-chapter" data-v2j-saved-day={day.day}>
                  <p className="v2j-eyebrow v2j-eyebrow--sage">
                    Ngày {String(day.day).padStart(2, "0")}
                    {timed ? ` · ${travelDate(timed.date)}` : ""}
                  </p>
                  <h2 className="v2j-serif mt-1 text-3xl">
                    {placeLabel(day.area) ?? (day.day === 1 ? "Ngày đến" : "Ngày tự do")}
                  </h2>
                  {day.visits.length ? (
                    <ol className="mt-5 grid gap-3">
                      {day.visits.map((visit, position) => {
                        const stop = timed?.visits[position];
                        return (
                          <li key={visit.place.id} className="v2j-moment-card">
                            <p className="flex items-center gap-1.5 text-xs text-[var(--v2j-ink-muted)]">
                              <Clock className="size-3.5 text-[var(--v2j-gold)]" aria-hidden="true" />
                              {stop
                                ? `${clock(stop.start_minute)} – ${clock(stop.end_minute)}`
                                : `Điểm ${position + 1}`}
                              {` · khoảng ${formatMinutes(visit.estimated_visit_minutes)}`}
                              {visit.place.category_label ? ` · ${visit.place.category_label}` : ""}
                            </p>
                            <h3 className="v2j-serif mt-1 text-2xl">{visit.place.name}</h3>
                            {visit.place.summary ? (
                              <p className="mt-1 text-sm leading-6 text-[var(--v2j-ink-muted)]">
                                {visit.place.summary}
                              </p>
                            ) : null}
                            <TicketStopNote
                              stop={plan?.tickets?.stops.find(
                                (item) => item.reference_id === visit.place.id,
                              )}
                            />
                          </li>
                        );
                      })}
                    </ol>
                  ) : (
                    <p className="mt-2 text-sm text-[var(--v2j-ink-muted)]">
                      Chưa xếp điểm tham quan cho ngày này.
                    </p>
                  )}
                </section>
              );
            })}
          </div>

          <aside className="v2j-sidebar" aria-label="Di chuyển và chi phí ước tính">
            <section className="v2j-dossier-card v2j-dossier-card--ivory">
              <h2 className="v2j-serif text-2xl">Di chuyển</h2>
              {legs.length ? (
                <ul className="mt-3 grid gap-3 text-sm leading-6">
                  {legs.map(({ label, option }) => (
                    <li key={label}>
                      <strong>{label}:</strong> {MODE_VI[option!.mode]}, {hubName(option!.origin_hub)}{" "}
                      → {hubName(option!.destination_hub)}
                      <br />
                      <span className="text-xs text-[var(--v2j-ink-muted)]">
                        {travelLegTime(option!.departure)} → {travelLegTime(option!.arrival)}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-3 text-sm leading-6 text-[var(--v2j-ink-muted)]">
                  Chưa chọn phương tiện liên tỉnh.
                </p>
              )}
            </section>
            {plan ? (
              <section className="v2j-dossier-card v2j-dossier-card--ivory">
                <h2 className="v2j-serif text-2xl">Chi phí ước tính</h2>
                <dl className="mt-3 grid gap-2 text-sm">
                  <div className="v2j-budget-row">
                    <dt>Di chuyển nội vùng</dt>
                    <dd>{formatVnd(localCost)}</dd>
                  </div>
                  <div className="v2j-budget-row">
                    <dt>Tổng di chuyển cả nhóm</dt>
                    <dd>{formatVnd(plan.estimated_transport_subtotal_vnd)}</dd>
                  </div>
                </dl>
                <p className="mt-3 text-xs leading-5 text-[var(--v2j-ink-muted)]">
                  Chỉ là ước tính mô phỏng. Chưa gồm lưu trú và ăn uống.
                  {plan.tickets ? " Vé tham quan được tính riêng ở dưới." : " Cũng chưa gồm vé tham quan."}
                </p>
              </section>
            ) : null}
            {plan?.tickets ? (
              <section className="v2j-dossier-card v2j-dossier-card--ivory" data-v2j-saved-tickets>
                <h2 className="v2j-serif text-2xl">Vé tham quan</h2>
                <TicketCosts tickets={plan.tickets} />
                <p className="mt-2 text-xs leading-5 text-[var(--v2j-ink-muted)]">
                  Giá và giờ mở cửa theo dữ liệu lúc bạn lưu, kiểm tra ngày{" "}
                  {travelDate(plan.tickets.checked_on)}.
                </p>
              </section>
            ) : null}
          </aside>
        </div>
      )}
    </article>
  );
}
