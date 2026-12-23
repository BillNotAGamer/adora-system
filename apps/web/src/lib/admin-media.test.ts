import assert from "node:assert/strict";
import test from "node:test";

import { adminMediaPreviewUrl, STATUS_TONE_MAP } from "./admin-client.ts";

test("adminMediaPreviewUrl builds governed preview proxy URL with variant and version", () => {
  const url = adminMediaPreviewUrl("11111111-1111-4111-8111-111111111111", "hero", 3);
  assert.equal(
    url,
    "/api/admin?path=media%2F11111111-1111-4111-8111-111111111111%2Fpreview&variant=hero&v=3",
  );
  assert.ok(!url.includes("r2.cloudflarestorage.com"));
});

test("admin status tone map classifies withdrawn and published media states", () => {
  assert.equal(STATUS_TONE_MAP.published, "success");
  assert.equal(STATUS_TONE_MAP.withdrawn, "warn");
  assert.equal(STATUS_TONE_MAP.draft, "neutral");
});
