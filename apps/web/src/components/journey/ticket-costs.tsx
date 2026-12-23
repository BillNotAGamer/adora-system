import { AlertTriangle } from "lucide-react";

import "@/components/journey/visiting.css";
import { formatVnd } from "@/lib/concierge-v2";
import {
  knownTickets,
  missingTickets,
  partyLabel,
  stopPrice,
  type TicketEstimate,
  type TicketStop,
} from "@/lib/visiting-info";

/** Price, hours and warnings of one planned stop. */
export function TicketStopNote({ stop }: Readonly<{ stop?: TicketStop | null }>) {
  if (!stop) return null;
  return (
    <div className="v2j-visiting" data-v2j-stop-ticket={stop.status}>
      <p>
        <span>
          Vé: <strong>{stop.price_vi}</strong>
          {stop.basis === "reported" ? " (giá tham khảo)" : ""} · Giờ: {stop.hours_vi}
        </span>
      </p>
      {stop.hours_warning_vi ? (
        <p className="v2j-visiting-warning" data-v2j-hours-warning>
          <AlertTriangle className="size-3.5" aria-hidden="true" />
          {stop.hours_warning_vi}
        </p>
      ) : null}
      {stop.note_vi ? <p>{stop.note_vi}</p> : null}
    </div>
  );
}

/** Admission costs of the whole trip: confirmed, reference and missing amounts stay apart. */
export function TicketCosts({ tickets }: Readonly<{ tickets: TicketEstimate }>) {
  const missing = missingTickets(tickets);
  return (
    <div className="v2j-ticket-costs" data-v2j-ticket-costs={tickets.complete ? "complete" : "incomplete"}>
      <p className="v2j-ticket-party">Tính cho {partyLabel(tickets)}.</p>
      <ul>
        {tickets.stops.map((stop) => (
          <li key={`${stop.day}-${stop.reference_id}`} data-v2j-ticket-row={stop.status}>
            <div className="v2j-visiting-row">
              <span>
                Ngày {stop.day} · {stop.name}
                {(stop.lines ?? []).map((line) => (
                  <small key={line.label_vi}>
                    {line.label_vi}: {line.quantity} ×{" "}
                    {line.unit_vnd ? formatVnd(line.unit_vnd) : "miễn phí"}
                  </small>
                ))}
                {stop.status === "unknown" ? <small>{stop.price_vi}</small> : null}
                {stop.note_vi && (stop.status === "partly" || stop.status === "unknown" || stop.status === "included") ? (
                  <small>{stop.note_vi}</small>
                ) : null}
              </span>
              <strong>{stopPrice(stop)}</strong>
            </div>
          </li>
        ))}
      </ul>
      <dl>
        <div className="v2j-visiting-row">
          <dt>Theo nơi quản lý hoặc cơ quan nhà nước</dt>
          <dd data-v2j-tickets-official>{formatVnd(tickets.official_vnd)}</dd>
        </div>
        <div className="v2j-visiting-row">
          <dt>Theo báo chí, cẩm nang (tham khảo)</dt>
          <dd data-v2j-tickets-reported>{formatVnd(tickets.reported_vnd)}</dd>
        </div>
        <div className="v2j-visiting-row">
          <dt>{tickets.complete ? "Cộng vé tham quan" : "Phần vé đã tính được"}</dt>
          <dd data-v2j-tickets-known>
            <strong>{formatVnd(knownTickets(tickets))}</strong>
          </dd>
        </div>
      </dl>
      {missing ? (
        <p className="v2j-visiting-warning" data-v2j-tickets-missing>
          <AlertTriangle className="size-3.5" aria-hidden="true" />
          {missing} Con số trên chưa phải toàn bộ tiền vé.
        </p>
      ) : null}
      <p>{tickets.note_vi} Bạn trả tiền vé tại điểm tham quan, không trả qua ADORA.</p>
    </div>
  );
}
