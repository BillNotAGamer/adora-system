import Link from "next/link";

import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";
import { OWNER_FACTS, ownerFact, type OwnerFacts } from "@/lib/owner-facts";

const POLICY_LINKS = [
  { href: "/terms", label: "Điều khoản dịch vụ" },
  { href: "/privacy", label: "Quyền riêng tư" },
  { href: "/refund-policy", label: "Hoàn tiền" },
  { href: "/support", label: "Hỗ trợ" },
];

/** Owner-supplied facts as a list. Missing ones read "Chưa được công bố", never a guess. */
export function FactList({ facts }: { facts: Array<[label: string, key: keyof OwnerFacts]> }) {
  return (
    <dl className="divide-y divide-[var(--adora-hairline)] border-y border-[var(--adora-hairline)]" data-owner-facts>
      {facts.map(([label, key]) => (
        <div key={key} className="grid gap-1 py-3 sm:grid-cols-[14rem_minmax(0,1fr)]">
          <dt className="text-[var(--adora-text-secondary)]">{label}</dt>
          <dd className="font-semibold" data-published={OWNER_FACTS[key] !== null}>{ownerFact(OWNER_FACTS[key])}</dd>
        </div>
      ))}
    </dl>
  );
}

export function PolicySection({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="grid gap-3">
      <h2 className="font-editorial text-2xl leading-tight">{title}</h2>
      {children}
    </section>
  );
}

export function PolicyPage({ path, title, intro, children }: {
  path: string;
  title: string;
  intro: string;
  children: React.ReactNode;
}) {
  return (
    <div className="min-h-dvh bg-[var(--adora-paper)] text-[var(--adora-ink)]">
      <SiteHeader tone="solid" />
      <main id="main-content" className="adora-container py-14 sm:py-20">
        <nav aria-label="Chính sách và hỗ trợ" className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
          {POLICY_LINKS.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              aria-current={link.href === path ? "page" : undefined}
              className="inline-flex min-h-11 items-center underline-offset-8 hover:underline! aria-[current=page]:font-semibold aria-[current=page]:underline!"
            >
              {link.label}
            </Link>
          ))}
        </nav>
        <h1 className="font-editorial mt-8 text-[clamp(2.4rem,5vw,4rem)] leading-tight tracking-[-0.03em]">{title}</h1>
        <p className="mt-4 max-w-[65ch] leading-8 text-[var(--adora-text-secondary)]">{intro}</p>
        <p className="mt-3 text-sm">Ngày hiệu lực: <strong>{ownerFact(OWNER_FACTS.effectiveDate)}</strong></p>
        <div className="mt-12 grid max-w-[70ch] gap-10 leading-8 [&_a]:underline! [&_a]:underline-offset-4 [&_li]:mt-2 [&_ul]:list-disc [&_ul]:pl-5">
          {children}
        </div>
      </main>
      <SiteFooter showCta={false} />
    </div>
  );
}
