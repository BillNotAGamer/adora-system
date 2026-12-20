import type { ApiComponents } from "@adora/api-client";

export type TicketEstimate = ApiComponents["schemas"]["TicketEstimate"];
export type TicketStop = TicketEstimate["stops"][number];

/** Admission and opening hours of one sight, already worded in Vietnamese by the API. */
export interface VisitingInfo {
  price_known: boolean;
  free: boolean;
  price_headline_vi: string;
  price_basis_vi: string | null;
  price_as_of_vi: string | null;
  tariffs: { ticket_vi: string; label_vi: string; price_vnd: number; price_vi: string; note_vi: string | null }[];
  extras: { name_vi: string; price_vi: string; mandatory: boolean; note_vi: string | null }[];
  price_note_vi: string | null;
  hours_known: boolean;
  hours_headline_vi: string;
  hours_basis_vi: string | null;
  hours_as_of_vi: string | null;
  closed_vi: string | null;
  last_entry_vi: string | null;
  hours_note_vi: string | null;
  booking_vi: string | null;
  access_vi: string | null;
  closure_vi: string | null;
  unknown_vi: string | null;
  checked_vi: string | null;
  sources: { publisher: string; url: string; dated_vi: string | null }[];
}

const vnd = (amount: number) => `${new Intl.NumberFormat("vi-VN").format(amount)} ₫`;

/** The known part of the ticket bill; never presented as the whole bill while prices are missing. */
export function knownTickets(tickets: TicketEstimate): number {
  return tickets.official_vnd + tickets.reported_vnd;
}

export function ticketHeadline(tickets: TicketEstimate): string {
  const known = knownTickets(tickets);
  if (tickets.complete) return known ? vnd(known) : "Miễn phí vào cửa";
  return known ? `Mới tính được ${vnd(known)}` : "Chưa đủ giá để tính";
}

/** Which sights are missing from the sum, in one sentence. Null when nothing is missing. */
export function missingTickets(tickets: TicketEstimate): string | null {
  const names = (status: TicketStop["status"]) =>
    tickets.stops.filter((stop) => stop.status === status).map((stop) => stop.name).join(", ");
  const parts = [
    tickets.unknown_count ? `Chưa tính được giá vé: ${names("unknown")}.` : null,
    tickets.partial_count ? `Mới tính một phần: ${names("partly")}.` : null,
  ].filter(Boolean);
  return parts.length ? parts.join(" ") : null;
}

export function stopPrice(stop: TicketStop): string {
  if (stop.status === "free") return "Miễn phí";
  if (stop.status === "included") return "Đã gồm";
  if (stop.total_vnd === null) return "Chưa tính được";
  if (stop.status !== "partly") return vnd(stop.total_vnd);
  return stop.total_vnd ? `Từ ${vnd(stop.total_vnd)}` : "Còn phí khác";
}

export function partyLabel(tickets: TicketEstimate): string {
  const ages = tickets.child_ages ?? [];
  const adults = `${tickets.adults} người lớn`;
  if (!ages.length) return adults;
  return `${adults}, ${ages.length} trẻ em (${ages.map((age) => (age ? `${age} tuổi` : "dưới 1 tuổi")).join(", ")})`;
}
