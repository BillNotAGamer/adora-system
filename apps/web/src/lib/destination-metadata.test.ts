import assert from "node:assert/strict";
import test from "node:test";

import { getDestinationTitle } from "./destination-metadata.ts";
import { ADORA_HOME_TITLE } from "./site-brand.ts";

test("uses the approved homepage title", () => {
  assert.equal(ADORA_HOME_TITLE, "ADORA — Hành trình cho riêng bạn");
});

test("uses published names for regional slugs and rejects invalid slugs", async () => {
  assert.equal(await getDestinationTitle("da-lat"), "Đà Lạt");
  assert.equal(await getDestinationTitle("ha-noi"), "Hà Nội");
  assert.equal(await getDestinationTitle("da-lat/../login"), "Thông tin điểm đến");
});