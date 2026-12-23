/** Photo credit with links to the original page and licence, as Creative Commons licences ask. */
export function PhotoCredit({
  text,
  sourceUrl,
  licenseUrl,
  className = "mt-0.5 text-[11px] text-[var(--v2j-ink-muted)]",
}: {
  text?: string | null;
  sourceUrl?: string | null;
  licenseUrl?: string | null;
  className?: string;
}) {
  if (!text) return null;
  return (
    <p className={className}>
      {sourceUrl ? (
        <a href={sourceUrl} target="_blank" rel="noreferrer" className="underline!">
          {text}
        </a>
      ) : (
        text
      )}
      {licenseUrl ? (
        <>
          {" · "}
          <a href={licenseUrl} target="_blank" rel="license noreferrer" className="underline!">
            Giấy phép
          </a>
        </>
      ) : null}
    </p>
  );
}
