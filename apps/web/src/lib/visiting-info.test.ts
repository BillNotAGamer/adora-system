import assert from "node:assert/strict";
import test from "node:test";
import { smartRequestSchema, INITIAL_SMART_REQUEST, ticketsSchema } from "./smart-travel.ts";
import { knownTickets, missingTickets, partyLabel, stopPrice, ticketHeadline, type TicketEstimate, type TicketStop } from "./visiting-info.ts";

const stop = (patch: Partial<TicketStop>): TicketStop => ({
  reference_id: "wikidata:Q1", name: "Hoàng thành", day: 1, status: "counted", basis: "official", price_vi: "100.000 ₫",
  hours_vi: "08:00–17:00", as_of_vi: "01/2026", lines: [], total_vnd: 200_000, note_vi: null, hours_warning_vi: null, ...patch,
});
const tickets = (patch: Partial<TicketEstimate>): TicketEstimate => ({
  dataset_version: "adora-visiting-info-v1", dataset_sha256: "a".repeat(64), checked_on: "2026-12-20", adults: 2, child_ages: [],
  stops: [stop({})], official_vnd: 200_000, reported_vnd: 0, unknown_count: 0, partial_count: 0, complete: true, note_vi: "Ghi chú", ...patch,
});
const unknown = stop({ name: "Nhà cổ", status: "unknown", basis: null, total_vnd: null, price_vi: "Chưa xác nhận được giá vé" });

test("a complete ticket bill shows its sum, and zero only when every sight is free", () => {
  assert.match(ticketHeadline(tickets({})), /^200\.000/);
  assert.equal(ticketHeadline(tickets({ stops: [stop({ status: "free", total_vnd: 0 })], official_vnd: 0 })), "Miễn phí vào cửa");
  assert.equal(missingTickets(tickets({})), null);
});

test("an unknown price is never shown as zero or as a full total", () => {
  const mixed = tickets({ stops: [stop({}), unknown], unknown_count: 1, complete: false });
  assert.equal(knownTickets(mixed), 200_000);
  assert.match(ticketHeadline(mixed), /^Mới tính được 200\.000/);
  assert.match(missingTickets(mixed) ?? "", /Nhà cổ/);
  const none = tickets({ stops: [unknown], official_vnd: 0, unknown_count: 1, complete: false });
  assert.equal(ticketHeadline(none), "Chưa đủ giá để tính");
  assert.equal(stopPrice(unknown), "Chưa tính được");
});

test("a partly known stop and the party are worded plainly", () => {
  assert.match(stopPrice(stop({ status: "partly" })), /^Từ 200\.000/);
  assert.equal(partyLabel(tickets({ child_ages: [0, 8] })), "2 người lớn, 2 trẻ em (dưới 1 tuổi, 8 tuổi)");
});

test("ticket data and children's ages are checked at the boundary", () => {
  assert.equal(ticketsSchema.safeParse(tickets({ stops: [stop({}), unknown] })).success, true);
  assert.equal(ticketsSchema.safeParse(tickets({ official_vnd: -1 })).success, false);
  const older = { ...INITIAL_SMART_REQUEST, child_ages: undefined }; // saved before ages existed
  assert.deepEqual(smartRequestSchema.parse(older).child_ages, []);
  assert.equal(smartRequestSchema.safeParse({ ...INITIAL_SMART_REQUEST, child_ages: [18] }).success, false);
});
