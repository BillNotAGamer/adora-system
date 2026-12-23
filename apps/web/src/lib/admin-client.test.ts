import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  type AdminStaffIdentity,
  STATUS_TONE_MAP,
  adminTravelPackDownloadUrl,
  formatVnd,
  hasAnyPermission,
  hasPermission,
} from "./admin-client.ts";

const editorStaff: AdminStaffIdentity = {
  id: "11111111-1111-1111-1111-111111111111",
  email: "editor@adora.local",
  display_name: "Content Editor",
  status: "active",
  roles: ["content_editor"],
  permissions: ["knowledge.read", "knowledge.edit", "media.manage"],
};

describe("admin-client helpers", () => {
  it("enforces least-privilege permission checks accurately", () => {
    assert.equal(hasPermission(editorStaff, "knowledge.edit"), true);
    assert.equal(hasPermission(editorStaff, "knowledge.publish"), false);
    assert.equal(hasPermission(null, "knowledge.read"), false);
    assert.equal(hasAnyPermission(editorStaff, ["staff.manage", "media.manage"]), true);
    assert.equal(hasAnyPermission(editorStaff, ["staff.manage", "settings.manage"]), false);
    assert.equal(hasAnyPermission(editorStaff, []), true);
  });

  it("formats VND currency and builds audited download URLs", () => {
    assert.match(formatVnd(100000), /100/);
    assert.equal(formatVnd(null), "—");
    const url = adminTravelPackDownloadUrl("00000000-0000-0000-0000-000000000001");
    assert.equal(
      url,
      "/api/admin?path=documents%2F00000000-0000-0000-0000-000000000001%2Ftravel-pack",
    );
  });

  it("maps operational statuses to semantic visual tones", () => {
    assert.equal(STATUS_TONE_MAP.published, "success");
    assert.equal(STATUS_TONE_MAP.in_review, "warn");
    assert.equal(STATUS_TONE_MAP.suspended, "danger");
    assert.equal(STATUS_TONE_MAP.restricted, "danger");
  });
});
