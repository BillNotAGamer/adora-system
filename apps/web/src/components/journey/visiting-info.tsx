import { AlertTriangle, Clock, Ticket } from "lucide-react";

import "@/components/journey/visiting.css";
import type { VisitingInfo } from "@/lib/visiting-info";

function basisNote(basis: string | null, asOf: string | null): string | null {
  return [basis, asOf ? `thông tin ${asOf}` : null].filter(Boolean).join(", ") || null;
}

/** Price and hours in two short lines; everything else waits behind "Chi tiết". */
export function VisitingFacts({
  info,
  detailed = false,
}: Readonly<{ info?: VisitingInfo | null; detailed?: boolean }>) {
  if (!info) return null;
  const hasDetails =
    info.tariffs.length > 1 || info.extras.length > 0 || info.sources.length > 0 || Boolean(info.access_vi);
  return (
    <div className="v2j-visiting" data-v2j-visiting={info.price_known ? "known" : "unknown"}>
      {info.closure_vi ? (
        <p className="v2j-visiting-warning">
          <AlertTriangle className="size-3.5" aria-hidden="true" />
          {info.closure_vi}
        </p>
      ) : null}
      {info.unknown_vi ? (
        <p data-v2j-visiting-unknown>{info.unknown_vi}</p>
      ) : (
        <>
          <p data-v2j-visiting-price>
            <Ticket className="size-3.5" aria-hidden="true" />
            <span>
              <span className="sr-only">Giá vé: </span>
              <strong>{info.price_headline_vi}</strong>
            </span>
          </p>
          <p data-v2j-visiting-hours>
            <Clock className="size-3.5" aria-hidden="true" />
            <span>
              <span className="sr-only">Giờ mở cửa: </span>
              {[info.hours_headline_vi, info.closed_vi, info.last_entry_vi].filter(Boolean).join(" · ")}
            </span>
          </p>
        </>
      )}
      {info.price_note_vi && !info.unknown_vi ? <p>{info.price_note_vi}</p> : null}
      {info.hours_note_vi && !info.hours_known ? <p>{info.hours_note_vi}</p> : null}
      {hasDetails ? (
        <details open={detailed}>
          <summary>Chi tiết giá vé và nguồn</summary>
          {info.tariffs.length ? (
            <ul>
              {info.tariffs.map((row, index) => (
                <li key={`${row.ticket_vi}-${row.label_vi}-${index}`} className="v2j-visiting-row">
                  <span>
                    {row.ticket_vi}: {row.label_vi}
                    {row.note_vi ? <small>{row.note_vi}</small> : null}
                  </span>
                  <strong>{row.price_vi}</strong>
                </li>
              ))}
            </ul>
          ) : null}
          {info.extras.length ? (
            <ul>
              {info.extras.map((row, index) => (
                <li key={`${row.name_vi}-${index}`} className="v2j-visiting-row">
                  <span>
                    {row.name_vi} {row.mandatory ? "(bắt buộc)" : "(tùy chọn)"}
                    {row.note_vi ? <small>{row.note_vi}</small> : null}
                  </span>
                  <strong>{row.price_vi}</strong>
                </li>
              ))}
            </ul>
          ) : null}
          {info.hours_note_vi && info.hours_known ? <p>{info.hours_note_vi}</p> : null}
          {info.booking_vi ? <p>{info.booking_vi}.</p> : null}
          {info.access_vi ? <p>{info.access_vi}</p> : null}
          {info.price_known && basisNote(info.price_basis_vi, info.price_as_of_vi) ? (
            <p>Giá vé: {basisNote(info.price_basis_vi, info.price_as_of_vi)}.</p>
          ) : null}
          {info.hours_known && basisNote(info.hours_basis_vi, info.hours_as_of_vi) ? (
            <p>Giờ mở cửa: {basisNote(info.hours_basis_vi, info.hours_as_of_vi)}.</p>
          ) : null}
          {info.sources.length ? (
            <p>
              Nguồn:{" "}
              {info.sources.map((source, index) => (
                <span key={source.url}>
                  {index ? "; " : ""}
                  <a href={source.url} target="_blank" rel="noreferrer">
                    {source.publisher}
                  </a>
                  {source.dated_vi ? ` (${source.dated_vi})` : ""}
                </span>
              ))}
              .
            </p>
          ) : null}
          {info.checked_vi ? <p>ADORA kiểm tra: {info.checked_vi}.</p> : null}
        </details>
      ) : null}
    </div>
  );
}
