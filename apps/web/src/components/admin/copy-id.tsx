"use client";

import { useState } from "react";

/** The whole identifier, selectable, with one click to copy it. */
export function CopyId({ value }: { value: string }) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setState("copied");
    } catch {
      setState("failed");
    }
    window.setTimeout(() => setState("idle"), 2000);
  }
  return (
    <span style={{ display: "inline-flex", flexWrap: "wrap", alignItems: "center", gap: 6 }}>
      <code className="ops-mono" style={{ overflowWrap: "anywhere", userSelect: "all" }}>{value}</code>
      <button type="button" className="ops-btn ops-btn-secondary ops-btn-sm" aria-label={`Sao chép ${value}`} onClick={() => void copy()}>
        <span aria-live="polite">{state === "copied" ? "Đã chép" : state === "failed" ? "Chọn để chép" : "Chép"}</span>
      </button>
    </span>
  );
}
