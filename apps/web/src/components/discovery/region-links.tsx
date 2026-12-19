import { ArrowUpRight } from "lucide-react";
import Link from "next/link";

const REGIONS = [
  { href: "/destinations/ha-noi", name: "Hà Nội", body: "Di tích, bảo tàng, hồ và phố cổ." },
  { href: "/destinations/da-nang-hoi-an", name: "Đà Nẵng – Hội An", body: "Biển, núi, phố cổ và làng nghề." },
  { href: "/destinations/da-lat", name: "Đà Lạt", body: "Hồ, thác, dinh thự và nhà thờ." },
] as const;

/** Links every region whose sights can be planned, so pages with Đà Lạt samples are not a dead end. */
export function RegionLinks({ heading }: { heading: string }) {
  return (
    <section aria-labelledby="region-links-heading" className="adora-container pb-[var(--adora-section-space)]">
      <h2 id="region-links-heading" className="font-editorial text-3xl tracking-[-0.03em]">
        {heading}
      </h2>
      <ul className="mt-6 grid gap-px border border-[var(--adora-hairline)] bg-[var(--adora-hairline)] md:grid-cols-3">
        {REGIONS.map((region) => (
          <li key={region.href} className="bg-[var(--adora-ivory)]">
            <Link href={region.href} className="group flex h-full min-h-28 items-start justify-between gap-4 p-6">
              <span>
                <span className="font-editorial block text-2xl tracking-[-0.02em]">{region.name}</span>
                <span className="mt-2 block text-sm leading-6 text-[var(--adora-text-secondary)]">{region.body}</span>
              </span>
              <ArrowUpRight
                className="mt-1 size-5 shrink-0 text-[var(--adora-sage)] transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5"
                aria-hidden="true"
              />
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
