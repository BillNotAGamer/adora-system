/**
 * Pure TypeScript safe Markdown AST parser for ADORA AI Concierge (V2-02 Section 6A).
 * Zero HTML passthrough; strictly validates link protocols.
 */

export type InlineToken =
  | { type: "text"; value: string }
  | { type: "bold"; value: string }
  | { type: "italic"; value: string }
  | { type: "code"; value: string }
  | { type: "link"; label: string; href: string; external: boolean };

export type MarkdownBlock =
  | { type: "hr" }
  | { type: "heading"; level: 1 | 2 | 3 | 4; tokens: InlineToken[] }
  | { type: "list"; ordered: boolean; items: InlineToken[][] }
  | { type: "paragraph"; tokens: InlineToken[] };

export function sanitizeLinkHref(rawHref: string): string | null {
  const trimmed = rawHref.trim();
  if (!trimmed) return null;
  if (trimmed.startsWith("/") && !trimmed.startsWith("//")) {
    return trimmed;
  }
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol === "https:" || parsed.protocol === "http:") {
      return parsed.toString();
    }
  } catch {
    return null;
  }
  return null;
}

const INLINE_TOKEN_RE = /(\[[^\]]+\]\([^)]+\)|\*\*[^*]+\*\*|`[^`]+`|\*[^*\n]+\*)/g;

export function parseInlineTokens(text: string): InlineToken[] {
  const tokens: InlineToken[] = [];
  let cursor = 0;

  for (const match of text.matchAll(INLINE_TOKEN_RE)) {
    const start = match.index ?? 0;
    const raw = match[0];
    if (start > cursor) {
      tokens.push({ type: "text", value: text.slice(cursor, start) });
    }
    if (raw.startsWith("**") && raw.endsWith("**") && raw.length > 4) {
      tokens.push({ type: "bold", value: raw.slice(2, -2) });
    } else if (raw.startsWith("*") && raw.endsWith("*") && raw.length > 2) {
      tokens.push({ type: "italic", value: raw.slice(1, -1) });
    } else if (raw.startsWith("`") && raw.endsWith("`") && raw.length > 2) {
      tokens.push({ type: "code", value: raw.slice(1, -1) });
    } else if (raw.startsWith("[")) {
      const linkMatch = /^\[([^\]]+)\]\(([^)]+)\)$/.exec(raw);
      if (linkMatch) {
        const label = linkMatch[1] ?? "";
        const safeHref = sanitizeLinkHref(linkMatch[2] ?? "");
        if (safeHref) {
          tokens.push({
            type: "link",
            label,
            href: safeHref,
            external: safeHref.startsWith("http://") || safeHref.startsWith("https://"),
          });
        } else {
          tokens.push({ type: "text", value: label });
        }
      } else {
        tokens.push({ type: "text", value: raw });
      }
    } else {
      tokens.push({ type: "text", value: raw });
    }
    cursor = start + raw.length;
  }

  if (cursor < text.length) {
    tokens.push({ type: "text", value: text.slice(cursor) });
  }
  return tokens;
}

export function parseMarkdownBlocks(content: string): MarkdownBlock[] {
  const lines = content.replace(/\r\n/g, "\n").split("\n");
  const blocks: MarkdownBlock[] = [];
  let idx = 0;

  while (idx < lines.length) {
    const trimmed = (lines[idx] ?? "").trim();
    if (!trimmed) {
      idx += 1;
      continue;
    }

    if (/^[-_*]{3,}$/.test(trimmed)) {
      blocks.push({ type: "hr" });
      idx += 1;
      continue;
    }

    const headingMatch = /^(#{1,4})\s+(.+)$/.exec(trimmed);
    if (headingMatch) {
      const level = Math.min(4, Math.max(1, headingMatch[1]?.length ?? 3)) as 1 | 2 | 3 | 4;
      const body = (headingMatch[2] ?? "").replace(/\s+#+$/, "");
      blocks.push({ type: "heading", level, tokens: parseInlineTokens(body) });
      idx += 1;
      continue;
    }

    if (/^(?:[-*•])\s+/.test(trimmed)) {
      const items: InlineToken[][] = [];
      while (idx < lines.length) {
        const m = /^(?:[-*•])\s+(.+)$/.exec((lines[idx] ?? "").trim());
        if (!m) break;
        items.push(parseInlineTokens(m[1] ?? ""));
        idx += 1;
      }
      blocks.push({ type: "list", ordered: false, items });
      continue;
    }

    if (/^\d+\.\s+/.test(trimmed)) {
      const items: InlineToken[][] = [];
      while (idx < lines.length) {
        const m = /^\d+\.\s+(.+)$/.exec((lines[idx] ?? "").trim());
        if (!m) break;
        items.push(parseInlineTokens(m[1] ?? ""));
        idx += 1;
      }
      blocks.push({ type: "list", ordered: true, items });
      continue;
    }

    const paraLines: string[] = [];
    while (idx < lines.length) {
      const l = (lines[idx] ?? "").trim();
      if (
        !l ||
        /^[-_*]{3,}$/.test(l) ||
        /^#{1,4}\s+/.test(l) ||
        /^(?:[-*•])\s+/.test(l) ||
        /^\d+\.\s+/.test(l)
      ) {
        break;
      }
      paraLines.push(l);
      idx += 1;
    }
    blocks.push({ type: "paragraph", tokens: parseInlineTokens(paraLines.join(" ")) });
  }

  return blocks;
}

/** Strict relative return-path validator compatible with future V2-03 /login & /register. */
export function sanitizeReturnPath(raw: string | null | undefined, fallback = "/journey"): string {
  if (!raw) return fallback;
  const trimmed = raw.trim();
  if (
    !trimmed.startsWith("/") ||
    trimmed.startsWith("//") ||
    trimmed.includes("\\") ||
    trimmed.includes("\r") ||
    trimmed.includes("\n") ||
    trimmed.length > 240
  ) {
    return fallback;
  }
  return trimmed;
}
