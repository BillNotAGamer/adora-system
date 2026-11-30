"use client";

/**
 * Deliberate editorial vector cartography & architectural artwork for destinations
 * without approved photography — NEVER mislabels another destination's photo.
 * Also renders the lightweight verified-coordinate Schematic Geographic Route SVG.
 */

export function EditorialDestinationArt({
  title,
  regionLabel,
  motif = "heritage",
  latitude,
  longitude,
}: Readonly<{
  title: string;
  regionLabel: string;
  motif?: "heritage" | "coastal" | "highland" | "discovery";
  latitude?: number;
  longitude?: number;
}>) {
  const accent =
    motif === "coastal"
      ? "#c9a86a"
      : motif === "highland"
        ? "#8fb19e"
        : motif === "heritage"
          ? "#d4b47a"
          : "#b89456";

  const bg =
    motif === "coastal"
      ? "#0d1c1d"
      : motif === "highland"
        ? "#101e19"
        : "#121916";

  const coordText =
    typeof latitude === "number" && typeof longitude === "number"
      ? `${latitude.toFixed(3)}°N · ${longitude.toFixed(3)}°E`
      : null;

  return (
    <div
      className="relative h-full w-full overflow-hidden select-none"
      style={{ backgroundColor: bg }}
      aria-hidden="true"
    >
      <svg
        viewBox="0 0 800 500"
        preserveAspectRatio="xMidYMid slice"
        className="h-full w-full"
      >
        <defs>
          <radialGradient id={`glow-${motif}`} cx="72%" cy="32%" r="65%">
            <stop offset="0%" stopColor={accent} stopOpacity="0.22" />
            <stop offset="100%" stopColor={bg} stopOpacity="0" />
          </radialGradient>
        </defs>
        <rect width="800" height="500" fill={bg} />
        <rect width="800" height="500" fill={`url(#glow-${motif})`} />

        {/* Subtle topographic / cartographic hairlines */}
        <g stroke={accent} strokeOpacity="0.18" fill="none" strokeWidth="1">
          <path d="M-40,390 C160,310 340,420 560,300 C690,230 760,260 840,210" />
          <path d="M-40,430 C190,340 360,455 590,335 C710,272 770,295 840,255" />
          <path d="M-40,470 C210,385 385,485 620,375 C730,320 790,340 840,305" />
          {motif === "heritage" ? (
            <>
              <circle cx="590" cy="180" r="115" strokeOpacity="0.22" />
              <circle cx="590" cy="180" r="78" strokeDasharray="3 5" strokeOpacity="0.28" />
              <line x1="440" y1="180" x2="740" y2="180" strokeOpacity="0.14" />
              <line x1="590" y1="45" x2="590" y2="315" strokeOpacity="0.14" />
            </>
          ) : motif === "coastal" ? (
            <>
              <path d="M40,260 Q260,210 460,260 T820,240" strokeOpacity="0.28" />
              <path d="M40,295 Q280,245 480,295 T820,275" strokeOpacity="0.2" />
              <circle cx="620" cy="150" r="56" strokeOpacity="0.26" />
            </>
          ) : (
            <>
              <polygon points="480,320 590,145 700,320" strokeOpacity="0.2" />
              <polygon points="560,320 655,180 760,320" strokeOpacity="0.14" />
            </>
          )}
        </g>

        {/* Cartographic framing lines */}
        <rect
          x="28"
          y="28"
          width="744"
          height="444"
          fill="none"
          stroke={accent}
          strokeOpacity="0.2"
          strokeWidth="1"
        />
        <text
          x="52"
          y="72"
          fill={accent}
          fillOpacity="0.88"
          fontSize="13"
          letterSpacing="3.2"
          fontWeight="600"
        >
          {regionLabel.toUpperCase()}
        </text>
        {coordText ? (
          <text
            x="748"
            y="72"
            textAnchor="end"
            fill="#e8e0d2"
            fillOpacity="0.58"
            fontSize="12"
            letterSpacing="1.6"
          >
            {coordText}
          </text>
        ) : null}
        <text
          x="52"
          y="436"
          fill="#f4eee4"
          fillOpacity="0.92"
          fontSize="44"
          fontFamily="Georgia, serif"
        >
          {title.slice(0, 28)}
        </text>
      </svg>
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
 * Lightweight verified-coordinate Schematic Geographic Route SVG (V2-02 Section 4D).
 * Explicitly plots relative reference coordinates and straight-line progression —
 * NEVER invents road geometry or driving durations.
 */
export function SchematicRouteMap({
  points,
  areaLabel,
}: Readonly<{
  points: SchematicPoint[];
  areaLabel?: string | null;
}>) {
  if (!points.length) {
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
  const height = 270;
  const padX = 58;
  const padY = 44;

  const projected = points.map((pt) => {
    const x = padX + ((pt.longitude - minLon) / lonSpan) * (width - padX * 2);
    // North up: larger latitude -> smaller y
    const y = height - padY - ((pt.latitude - minLat) / latSpan) * (height - padY * 2);
    return { ...pt, x, y };
  });

  const polyline = projected.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");

  return (
    <figure className="v2j-dossier-card v2j-dossier-card--obsidian" data-v2j-schematic-map>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <span className="v2j-eyebrow">Sơ đồ toạ độ tham chiếu · Đường chim bay</span>
        {areaLabel ? (
          <span className="text-xs text-[#d6cec0]">{areaLabel}</span>
        ) : null}
      </div>

      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label={`Sơ đồ tương đối của ${points.length} điểm tham chiếu có nguồn`}
        className="w-full"
        style={{ background: "#09110e", border: "1px solid rgba(244,238,228,0.12)" }}
      >
        {/* Reference grid */}
        <g stroke="rgba(244,238,228,0.08)" strokeWidth="1">
          <line x1="0" y1="68" x2={width} y2="68" />
          <line x1="0" y1="135" x2={width} y2="135" />
          <line x1="0" y1="202" x2={width} y2="202" />
          <line x1="160" y1="0" x2="160" y2={height} />
          <line x1="320" y1="0" x2="320" y2={height} />
          <line x1="480" y1="0" x2="480" y2={height} />
        </g>

        {/* Straight-line progression (explicitly dashed so never confused with road routing) */}
        {projected.length >= 2 ? (
          <polyline
            points={polyline}
            fill="none"
            stroke="#c9a76a"
            strokeWidth="1.75"
            strokeDasharray="5 5"
            strokeOpacity="0.82"
          />
        ) : null}

        {/* Verified reference nodes (numbered pins; full labels in clean legend below to prevent overlap) */}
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
        Sơ đồ biểu diễn vị trí tương đối từ toạ độ tham chiếu đã đối chiếu và đường nối thẳng theo thứ tự ngày; không phải tuyến đường bộ hay thời gian lái xe thực tế.
      </figcaption>
    </figure>
  );
}
