import type { Metadata } from "next";

import { ExperienceBrowser } from "@/components/discovery/experience-browser";
import { PlannerCta } from "@/components/discovery/planner-cta";
import { RegionLinks } from "@/components/discovery/region-links";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";
import { DemoBadge } from "@/components/ui/demo-badge";
import { PageIntro } from "@/components/ui/page-intro";
import { EXPERIENCES } from "@/lib/demo";

export const metadata: Metadata = {
  title: "Trải nghiệm",
  description:
    "Gợi ý trải nghiệm tại Đà Lạt: thiên nhiên, cà phê, văn hóa và thư giãn. Thông tin tham khảo, chưa gồm giá.",
};

export default function ExperiencesPage() {
  return (
    <>
      <SiteHeader tone="solid" current="experiences" />
      <main id="main-content" className="overflow-x-clip">
        <PageIntro
          eyebrow="Trải nghiệm"
          title={
            <>
              Gợi ý trải nghiệm tại <em className="font-normal text-[var(--adora-sage)]">Đà Lạt.</em>
            </>
          }
          aside={<DemoBadge provenance="editorial" />}
        >
          <p>
            Gợi ý tham khảo, chưa gồm giá hay giờ mở cửa.
          </p>
        </PageIntro>

        <section aria-labelledby="collection-heading" className="pb-[var(--adora-section-space)]">
          <div className="adora-container">
            <h2 id="collection-heading" className="sr-only">
              Bộ sưu tập trải nghiệm
            </h2>
            <ExperienceBrowser experiences={[...EXPERIENCES]} />
          </div>
        </section>

        <RegionLinks heading="Xem điểm tham quan theo vùng" />

        <PlannerCta
          heading="Xếp trải nghiệm thành lịch trình."
          body="Mở Trợ lý ADORA để xếp các trải nghiệm này thành lịch trình theo ngày."
        />
      </main>
      <SiteFooter showCta={false} />
    </>
  );
}
