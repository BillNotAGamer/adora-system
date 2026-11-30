import assert from "node:assert/strict";
import test from "node:test";

import {
  parseMarkdownBlocks,
  sanitizeLinkHref,
  sanitizeReturnPath,
} from "./safe-markdown-parser.ts";

test("SafeMarkdown parses headings, bold, italic, lists, and safe links without raw ### or * artifacts", () => {
  const md = [
    "### Thông tin di chuyển & Chi phí mô phỏng",
    "",
    "* **Phương thức:** Chuyến bay khứ hồi *SGN – HAN*",
    "* Xem chi tiết tại [Không gian Hành trình](/journey)",
    "",
    "1. Ngày 1: Phố cổ Hà Nội",
    "2. Ngày 2: Bảo tàng Dân tộc học",
  ].join("\n");

  const blocks = parseMarkdownBlocks(md);
  assert.equal(blocks.length, 3);
  assert.equal(blocks[0]?.type, "heading");
  assert.equal(blocks[1]?.type, "list");
  assert.equal(blocks[1]?.type === "list" && blocks[1].ordered, false);
  assert.equal(blocks[2]?.type, "list");
  assert.equal(blocks[2]?.type === "list" && blocks[2].ordered, true);

  if (blocks[0]?.type === "heading") {
    assert.equal(blocks[0].tokens[0]?.type, "text");
    assert.ok(blocks[0].tokens[0]?.type === "text" && !blocks[0].tokens[0].value.includes("###"));
  }
  if (blocks[1]?.type === "list") {
    assert.ok(blocks[1].items[0]?.some((t) => t.type === "bold" && t.value === "Phương thức:"));
    assert.ok(blocks[1].items[0]?.some((t) => t.type === "italic" && t.value === "SGN – HAN"));
    assert.ok(
      blocks[1].items[1]?.some(
        (t) => t.type === "link" && t.href === "/journey" && t.external === false,
      ),
    );
  }
});

test("SafeMarkdown blocks dangerous URL schemes and preserves untrusted HTML as inert plain text", () => {
  assert.equal(sanitizeLinkHref("javascript:alert(1)"), null);
  assert.equal(sanitizeLinkHref("data:text/html,<script>alert(1)</script>"), null);
  assert.equal(sanitizeLinkHref("//evil.example.com"), null);
  assert.equal(sanitizeLinkHref("/destinations/da-lat"), "/destinations/da-lat");
  assert.equal(sanitizeLinkHref("https://adora.example.com"), "https://adora.example.com/");

  const blocks = parseMarkdownBlocks(
    '<script>evil()</script> [click](javascript:alert(1))',
  );
  assert.equal(blocks.length, 1);
  if (blocks[0]?.type === "paragraph") {
    assert.ok(blocks[0].tokens.every((t) => t.type !== "link"));
  }
});

test("sanitizeReturnPath prevents open redirects for V2-03 compatible auth handoff", () => {
  assert.equal(sanitizeReturnPath("/journey/123"), "/journey/123");
  assert.equal(sanitizeReturnPath("/checkout?journey=abc"), "/checkout?journey=abc");
  assert.equal(sanitizeReturnPath("https://evil.invalid"), "/journey");
  assert.equal(sanitizeReturnPath("//evil.invalid/phish"), "/journey");
  assert.equal(sanitizeReturnPath("javascript:alert(1)"), "/journey");
  assert.equal(sanitizeReturnPath(null, "/checkout"), "/checkout");
});
