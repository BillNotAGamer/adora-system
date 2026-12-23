import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  buildAuthHref,
  evaluatePasswordPolicy,
  sanitizeAuthReturnPath,
} from "./account-client.ts";

describe("ADORA V2-03 account-client security helpers", () => {
  it("sanitizes return paths and blocks open redirects and auth loops", () => {
    assert.equal(sanitizeAuthReturnPath("/journey/abc-123"), "/journey/abc-123");
    assert.equal(sanitizeAuthReturnPath("/checkout?journey=123"), "/checkout?journey=123");
    assert.equal(sanitizeAuthReturnPath("https://evil.example/phish"), "/account");
    assert.equal(sanitizeAuthReturnPath("//evil.example/path"), "/account");
    assert.equal(sanitizeAuthReturnPath("/\\evil.example"), "/account");
    assert.equal(sanitizeAuthReturnPath("javascript:alert(1)"), "/account");
    assert.equal(sanitizeAuthReturnPath("/login?returnTo=/account"), "/account");
    assert.equal(sanitizeAuthReturnPath("/register"), "/account");
    assert.equal(sanitizeAuthReturnPath("/reset-password?token=secret"), "/account");
    assert.equal(sanitizeAuthReturnPath("user@evil.com"), "/account");
  });

  it("builds safe auth handoff URLs without leaking unsafe returnTo", () => {
    assert.equal(
      buildAuthHref("/login", { returnTo: "/journey/123", handoff: "attach" }),
      "/login?returnTo=%2Fjourney%2F123&handoff=attach",
    );
    assert.equal(
      buildAuthHref("/register", { returnTo: "https://evil.example", handoff: "attach" }),
      "/register?handoff=attach",
    );
    assert.equal(buildAuthHref("/login", { returnTo: "/account" }), "/login");
    assert.equal(
      buildAuthHref("/verify-email", { email: " a+b@example.com ", returnTo: "/checkout", handoff: "attach" }),
      "/verify-email?email=a%2Bb%40example.com&returnTo=%2Fcheckout&handoff=attach",
    );
  });

  it("enforces the strong 12+ char mixed-class password policy", () => {
    assert.equal(evaluatePasswordPolicy("short").allPassed, false);
    assert.equal(evaluatePasswordPolicy("alllowercase123!").allPassed, false);
    assert.equal(evaluatePasswordPolicy("ALLUPPERCASE123!").allPassed, false);
    assert.equal(evaluatePasswordPolicy("NoDigitsHere!!").allPassed, false);
    assert.equal(evaluatePasswordPolicy("NoSymbolsHere123").allPassed, false);
    assert.equal(evaluatePasswordPolicy("AdoraStrong2026!").allPassed, true);
  });
});
