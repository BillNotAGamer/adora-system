"use client";

/**
 * Deliberate editorial vector cartography & architectural artwork for destinations
 * without approved photography — NEVER mislabels another destination's photo,
 * and clearly distinguishes illustration from real destination photography.
 * Also renders the verified-coordinate Schematic Geographic Route SVG (only when >= 2 points).
 */

export type EditorialMotif = "heritage" | "coastal" | "highland" | "karst" | "discovery";

export function EditorialDestinationArt({
  title,
  regionLabel,
  motif = "heritage",
  latitude,
  longitude,
  hideTitle = false,
  caption = "Minh hoạ biên tập · Không phải ảnh chụp địa điểm",
}: Readonly<{
  title: string;
  regionLabel: string;
  motif?: EditorialMotif;
  latitude?: number;
  longitude?: number;
  hideTitle?: boolean;
  caption?: string;
}>) {
  const palette: Record<
    EditorialMotif,
    { bg: string; bgDeep: string; accent: string; secondary: string }
  > = {
    heritage: { bg: "#141d1a", bgDeep: "#0a110f", accent: "#d4b47a", secondary: "#7b9187" },
    coastal: { bg: "#0e1d20", bgDeep: "#081214", accent: "#c9a86a", secondary: "#6a959d" },
    highland: { bg: "#10201a", bgDeep: "#08130f", accent: "#a6c0ad", secondary: "#c9a86a" },
    karst: { bg: "#131b1a", bgDeep: "#09100f", accent: "#c7aa74", secondary: "#6b847d" },
    discovery: { bg: "#151c19", bgDeep: "#0b110f", accent: "#b89456", secondary: "#748b81" },
  };
  const pal = palette[motif];
  const gradId = `adora-art-${motif}-${title.length}`;

  const coordText =
    typeof latitude === "number" && typeof longitude === "number"
      ? `${latitude.toFixed(3)}°N · ${longitude.toFixed(3)}°E`
      : null;

  return (
    <div
      className="relative h-full w-full overflow-hidden select-none"
      style={{ backgroundColor: pal.bgDeep }}
      aria-hidden="true"
    >
      <svg
        viewBox="0 0 800 500"
        preserveAspectRatio="xMidYMid slice"
        className="h-full w-full"
      >
        <defs>
          <radialGradient id={`${gradId}-glow`} cx="74%" cy="28%" r="68%">
            <stop offset="0%" stopColor={pal.accent} stopOpacity="0.24" />
            <stop offset="55%" stopColor={pal.bg} stopOpacity="0.4" />
            <stop offset="100%" stopColor={pal.bgDeep} stopOpacity="0.96" />
          </radialGradient>
          <linearGradient id={`${gradId}-fade`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={pal.bgDeep} stopOpacity="0.1" />
            <stop offset="100%" stopColor={pal.bgDeep} stopOpacity="0.88" />
          </linearGradient>
        </defs>

        <rect width="800" height="500" fill={pal.bgDeep} />
        <rect width="800" height="500" fill={`url(#${gradId}-glow)`} />

        {/* Subtle cartographic elevation lines */}
        <g stroke={pal.accent} strokeOpacity="0.14" fill="none" strokeWidth="1">
          <path d="M-40,380 C150,305 330,415 555,295 C685,225 760,255 840,205" />
          <path d="M-40,420 C180,335 355,445 585,330 C705,268 770,290 840,248" />
          <path d="M-40,460 C205,378 380,478 615,368 C725,314 790,335 840,298" />
        </g>

        {/* Location-appropriate architectural / geographic motif */}
        {motif === "heritage" ? (
          <g fill="none" stroke={pal.accent}>
            {/* Hanoi Old Quarter arches & Hoan Kiem concentric lake ripples */}
            <circle cx="595" cy="185" r="132" strokeOpacity="0.16" strokeWidth="1" />
            <circle
              cx="595"
              cy="185"
              r="94"
              strokeDasharray="3 6"
              strokeOpacity="0.28"
              strokeWidth="1.2"
            />
            <circle cx="595" cy="185" r="54" strokeOpacity="0.22" strokeWidth="1" />
            <path
              d="M475,355 L475,245 Q510,200 545,245 L545,355 M560,355 L560,230 Q595,180 630,230 L630,355 M645,355 L645,245 Q680,200 715,245 L715,355"
              strokeOpacity="0.3"
              strokeWidth="1.25"
            />
            <line x1="450" y1="355" x2="740" y2="355" strokeOpacity="0.24" strokeWidth="1" />
            <line x1="595" y1="38" x2="595" y2="330" strokeOpacity="0.12" strokeWidth="1" />
          </g>
        ) : motif === "coastal" ? (
          <g fill="none" stroke={pal.accent}>
            {/* Da Nang peninsula sweep + Hoi An geometric lantern lattice */}
            <path
              d="M30,275 Q240,210 460,268 T820,235"
              stroke={pal.secondary}
              strokeOpacity="0.42"
              strokeWidth="1.4"
            />
            <path
              d="M30,308 Q260,248 480,302 T820,270"
              stroke={pal.secondary}
              strokeOpacity="0.28"
              strokeWidth="1.1"
            />
            <path
              d="M30,340 Q280,285 500,336 T820,305"
              strokeOpacity="0.18"
              strokeWidth="1"
            />
            <polygon
              points="615,112 652,138 652,188 615,214 578,188 578,138"
              strokeOpacity="0.34"
              strokeWidth="1.2"
            />
            <polygon
              points="615,128 638,146 638,180 615,198 592,180 592,146"
              strokeDasharray="2 4"
              strokeOpacity="0.26"
              strokeWidth="1"
            />
            <line x1="615" y1="88" x2="615" y2="112" strokeOpacity="0.3" strokeWidth="1" />
          </g>
        ) : motif === "karst" ? (
          <g fill="none" stroke={pal.accent}>
            {/* Limestone karst peaks & cave arch silhouette */}
            <path
              d="M380,365 Q435,205 495,280 Q560,125 630,265 Q690,175 765,365"
              strokeOpacity="0.32"
              strokeWidth="1.4"
            />
            <path
              d="M495,365 C515,255 615,255 635,365"
              stroke={pal.secondary}
              strokeOpacity="0.45"
              strokeWidth="1.5"
            />
            <path
              d="M522,365 C538,288 592,288 608,365"
              strokeDasharray="3 5"
              strokeOpacity="0.28"
              strokeWidth="1"
            />
            <line x1="360" y1="365" x2="770" y2="365" strokeOpacity="0.22" strokeWidth="1" />
          </g>
        ) : motif === "highland" ? (
          <g fill="none" stroke={pal.accent}>
            {/* Layered highland ridges & pine-canopy rhythm */}
            <path
              d="M0,335 Q180,255 370,305 T800,245"
              strokeOpacity="0.32"
              strokeWidth="1.4"
            />
            <path
              d="M0,375 Q220,295 440,340 T800,285"
              stroke={pal.secondary}
              strokeOpacity="0.26"
              strokeWidth="1.1"
            />
            <circle cx="620" cy="145" r="46" strokeOpacity="0.24" strokeWidth="1" />
          </g>
        ) : (
          <g fill="none" stroke={pal.accent}>
            {/* Geographic exploration compass */}
            <circle cx="605" cy="185" r="102" strokeOpacity="0.2" strokeWidth="1" />
            <circle
              cx="605"
              cy="185"
              r="68"
              strokeDasharray="3 5"
              strokeOpacity="0.26"
              strokeWidth="1"
            />
            <polygon
              points="605,98 616,174 692,185 616,196 605,272 594,196 518,185 594,174"
              strokeOpacity="0.3"
              strokeWidth="1.1"
            />
          </g>
        )}

        <rect width="800" height="500" fill={`url(#${gradId}-fade)`} />

        {/* Subtle editorial frame */}
        <rect
          x="26"
          y="26"
          width="748"
          height="448"
          fill="none"
          stroke={pal.accent}
          strokeOpacity="0.16"
          strokeWidth="1"
        />

        {!hideTitle ? (
          <>
            <text
              x="48"
              y="66"
              fill={pal.accent}
              fillOpacity="0.88"
              fontSize="12"
              letterSpacing="3"
              fontWeight="600"
            >
              {regionLabel.toUpperCase()}
            </text>
            {coordText ? (
              <text
                x="752"
                y="66"
                textAnchor="end"
                fill="#e8e0d2"
                fillOpacity="0.56"
                fontSize="11.5"
                letterSpacing="1.4"
              >
                {coordText}
              </text>
            ) : null}
            <text
              x="48"
              y="428"
              fill="#f4eee4"
              fillOpacity="0.92"
              fontSize="40"
              fontFamily="var(--font-display), Georgia, serif"
            >
              {title.slice(0, 28)}
            </text>
          </>
        ) : null}
      </svg>

      {caption ? (
        <span
          className="pointer-events-none absolute right-3 bottom-3 px-2 py-0.5 text-[10px] tracking-[0.12em] uppercase"
          style={{
            background: "rgba(9, 17, 14, 0.72)",
            color: "#d4cbb9",
            border: "1px solid rgba(244, 238, 228, 0.14)",
          }}
        >
          {caption}
        </span>
      ) : null}
    </div>
  );
}

export interface SchematicPoint {
  id: string;
  label: string;
  day: number;
  order: number;
  latitude: number;
  longitude: number;
}

/**
 * Lightweight verified-coordinate Schematic Geographic Route SVG.
 * Only renders when >= 2 verified points provide meaningful relative spatial context.
 * Never renders an oversized single-coordinate map just to fill space.
 */
export function SchematicRouteMap({
  points,
  areaLabel,
}: Readonly<{
  points: SchematicPoint[];
  areaLabel?: string | null;
}>) {
  if (points.length < 2) {
    return null;
  }

  const lats = points.map((p) => p.latitude);
  const lons = points.map((p) => p.longitude);
  const minLat = Math.min(...lats);
  const maxLat = Math.max(...lats);
  const minLon = Math.min(...lons);
  const maxLon = Math.max(...lons);
  const latSpan = Math.max(maxLat - minLat, 0.015);
  const lonSpan = Math.max(maxLon - minLon, 0.015);

  const width = 640;
  const height = 260;
  const padX = 56;
  const padY = 42;

  const projected = points.map((pt) => {
    const x = padX + ((pt.longitude - minLon) / lonSpan) * (width - padX * 2);
    const y = height - padY - ((pt.latitude - minLat) / latSpan) * (height - padY * 2);
    return { ...pt, x, y };
  });

  const polyline = projected.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");

  return (
    <figure className="v2j-dossier-card v2j-dossier-card--obsidian" data-v2j-schematic-map>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <span className="v2j-eyebrow">Sơ đồ toạ độ tham chiếu · Đường chim bay</span>
        {areaLabel ? <span className="text-xs text-[#d6cec0]">{areaLabel}</span> : null}
      </div>

      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label={`Sơ đồ tương đối của ${points.length} điểm tham chiếu có nguồn`}
        className="w-full"
        style={{ background: "#09110e", border: "1px solid rgba(244,238,228,0.12)" }}
      >
        <g stroke="rgba(244,238,228,0.07)" strokeWidth="1">
          <line x1="0" y1="65" x2={width} y2="65" />
          <line x1="0" y1="130" x2={width} y2="130" />
          <line x1="0" y1="195" x2={width} y2="195" />
          <line x1="160" y1="0" x2="160" y2={height} />
          <line x1="320" y1="0" x2="320" y2={height} />
          <line x1="480" y1="0" x2="480" y2={height} />
        </g>

        <polyline
          points={polyline}
          fill="none"
          stroke="#c9a76a"
          strokeWidth="1.7"
          strokeDasharray="5 5"
          strokeOpacity="0.82"
        />

        {projected.map((pt) => (
          <g key={`${pt.day}-${pt.id}-${pt.order}`}>
            <title>{`${pt.order}. ${pt.label} (${pt.latitude.toFixed(4)}°N, ${pt.longitude.toFixed(4)}°E)`}</title>
            <circle
              cx={pt.x}
              cy={pt.y}
              r="12"
              fill="#152b24"
              stroke="#d4b47a"
              strokeWidth="1.6"
            />
            <text
              x={pt.x}
              y={pt.y + 3.8}
              textAnchor="middle"
              fill="#f7f3eb"
              fontSize="10.5"
              fontWeight="700"
            >
              {pt.order}
            </text>
          </g>
        ))}
      </svg>

      <ol className="mt-3 grid grid-cols-1 gap-1.5 text-xs text-[#e2dacb] sm:grid-cols-2">
        {projected.map((pt) => (
          <li
            key={`legend-${pt.day}-${pt.id}-${pt.order}`}
            className="flex items-center gap-2 truncate"
          >
            <span className="inline-flex size-5 shrink-0 items-center justify-center rounded-full border border-[#d4b47a]/70 bg-[#152b24] text-[10px] font-bold text-[#f7f3eb]">
              {pt.order}
            </span>
            <span className="truncate">{pt.label}</span>
          </li>
        ))}
      </ol>

      <figcaption className="mt-3 text-xs leading-relaxed text-[#bdb4a4]">
        Vị trí tương đối từ toạ độ nguồn và đường nối thẳng theo thứ tự — không phải tuyến đường bộ hay thời gian di chuyển thực tế.
      </figcaption>
    </figure>
  );
}
