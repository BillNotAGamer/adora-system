import { ArrowUpRight } from "lucide-react";
import Link from "next/link";

import { PLANNED_REGIONS } from "@/lib/regions";

/** Links every region whose sights can be planned, so pages with Đà Lạt samples are not a dead end. */
export function RegionLinks({ heading }: { heading: string }) {
  return (
    <section aria-labelledby="region-links-heading" className="adora-container pb-[var(--adora-section-space)]">
      <h2 id="region-links-heading" className="font-editorial text-3xl tracking-[-0.03em]">
        {heading}
      </h2>
      <ul className="mt-6 grid gap-px border border-[var(--adora-hairline)] bg-[var(--adora-hairline)] sm:grid-cols-2 lg:grid-cols-3">
        {PLANNED_REGIONS.map((region) => (
          <li key={region.key} className="bg-[var(--adora-ivory)]">
            <Link
              href={`/destinations/${region.slug}`}
              className="group flex h-full min-h-24 items-start justify-between gap-4 p-5"
            >
              <span>
                <span className="font-editorial block text-xl tracking-[-0.02em]">{region.name}</span>
                <span className="mt-1.5 block text-sm leading-6 text-[var(--adora-text-secondary)]">{region.line}</span>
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
