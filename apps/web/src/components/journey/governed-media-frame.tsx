"use client";

import Image from "next/image";
import { useState, type ReactNode } from "react";

interface GovernedMediaFrameProps {
  src: string | null | undefined;
  alt: string;
  sizes: string;
  priority?: boolean;
  className?: string;
  imgClassName?: string;
  fallback: ReactNode;
  badge?: string | null;
  testId?: string;
}

/**
 * Resilient governed media renderer with reserved container geometry (preventing CLS),
 * unoptimized pass-through for /api/ governed endpoints (preventing stale Next.js image
 * caching after withdrawal or replacement), and graceful fallback when withdrawn/missing.
 */
export function GovernedMediaFrame({
  src,
  alt,
  sizes,
  priority = false,
  className = "relative h-full w-full overflow-hidden",
  imgClassName = "object-cover",
  fallback,
  badge,
  testId,
}: Readonly<GovernedMediaFrameProps>) {
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  const canRender = Boolean(src && failedSrc !== src);

  if (!canRender || !src) {
    return <div className={className}>{fallback}</div>;
  }

  return (
    <div className={className} data-governed-media={testId}>
      <Image
        src={src}
        alt={alt}
        fill
        priority={priority}
        unoptimized={src.startsWith("/api/")}
        sizes={sizes}
        className={imgClassName}
        onError={() => setFailedSrc(src)}
      />
      {badge ? (
        <span
          className="pointer-events-none absolute right-3 bottom-3 z-10 max-w-[85%] truncate px-2 py-0.5 text-[10px] tracking-[0.1em] uppercase"
          style={{
            background: "rgba(9, 17, 14, 0.76)",
            color: "#e6decb",
            border: "1px solid rgba(244, 238, 228, 0.16)",
          }}
        >
          {badge}
        </span>
      ) : null}
    </div>
  );
}
