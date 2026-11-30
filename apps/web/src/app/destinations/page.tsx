import type { Metadata } from "next";

import { NationalDestinationDiscovery } from "@/components/discovery/national-destination-discovery";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";
import { DemoBadge } from "@/components/ui/demo-badge";
import { PageIntro } from "@/components/ui/page-intro";

export const metadata: Metadata = {
  title: "Điểm đến Việt Nam",
  description:
    "Khám phá 170 tham chiếu địa lý trên 34 tỉnh/thành cùng 3 cụm hỗ trợ ghép lịch trình chi tiết và AI Travel Concierge của ADORA.",
};

export default function DestinationsPage() {
  return (
    <div className="v2j-page">
      <SiteHeader tone="solid" current="destinations" />
      <main id="main-content" className="overflow-x-clip">
        <PageIntro
          eyebrow="Khám phá Điểm đến"
          title={
            <>
              Những miền đất để <em className="font-normal text-[var(--adora-sage)]">đi chậm và hiểu sâu.</em>
            </>
          }
          aside={<DemoBadge provenance="editorial" />}
        >
          <p>
            Danh mục tham chiếu có đối chiếu nguồn trên 34 đơn vị hành chính Việt Nam — phân tách rõ ràng giữa ba cụm đã hỗ trợ ghép lịch trình chi tiết và các điểm/vùng khám phá địa lý.
          </p>
        </PageIntro>

        <NationalDestinationDiscovery />
      </main>
      <SiteFooter />
    </div>
  );
}
