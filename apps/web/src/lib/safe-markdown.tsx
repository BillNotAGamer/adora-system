"use client";

import type { ReactNode } from "react";

import {
  parseMarkdownBlocks,
  type InlineToken,
} from "@/lib/safe-markdown-parser";

function renderInline(tokens: InlineToken[], keyPrefix: string): ReactNode[] {
  return tokens.map((tok, i) => {
    const key = `${keyPrefix}-${i}`;
    switch (tok.type) {
      case "bold":
        return <strong key={key}>{tok.value}</strong>;
      case "italic":
        return <em key={key}>{tok.value}</em>;
      case "code":
        return (
          <code key={key} className="v2-md-code">
            {tok.value}
          </code>
        );
      case "link":
        return (
          <a
            key={key}
            href={tok.href}
            className="v2-md-link"
            rel={tok.external ? "noopener noreferrer nofollow" : undefined}
            target={tok.external ? "_blank" : undefined}
          >
            {tok.label}
          </a>
        );
      default:
        return tok.value;
    }
  });
}

export function SafeMarkdown({ content }: Readonly<{ content: string }>) {
  const blocks = parseMarkdownBlocks(content);
  return (
    <div className="v2-md-root">
      {blocks.map((block, idx) => {
        if (block.type === "hr") {
          return <hr key={`hr-${idx}`} className="v2-md-hr" />;
        }
        if (block.type === "heading") {
          return block.level <= 2 ? (
            <h4 key={`h-${idx}`} className="v2-md-h4">
              {renderInline(block.tokens, `h-${idx}`)}
            </h4>
          ) : (
            <h5 key={`h-${idx}`} className="v2-md-h5">
              {renderInline(block.tokens, `h-${idx}`)}
            </h5>
          );
        }
        if (block.type === "list") {
          return block.ordered ? (
            <ol key={`ol-${idx}`} className="v2-md-list v2-md-list--ordered">
              {block.items.map((item, j) => (
                <li key={`oli-${idx}-${j}`}>{renderInline(item, `oli-${idx}-${j}`)}</li>
              ))}
            </ol>
          ) : (
            <ul key={`ul-${idx}`} className="v2-md-list">
              {block.items.map((item, j) => (
                <li key={`uli-${idx}-${j}`}>{renderInline(item, `uli-${idx}-${j}`)}</li>
              ))}
            </ul>
          );
        }
        return (
          <p key={`p-${idx}`} className="v2-md-p">
            {renderInline(block.tokens, `p-${idx}`)}
          </p>
        );
      })}
    </div>
  );
}
