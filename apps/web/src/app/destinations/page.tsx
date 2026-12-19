import type { Metadata } from "next";

import { NationalDestinationDiscovery } from "@/components/discovery/national-destination-discovery";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";

export const metadata: Metadata = {
  alternates: { canonical: "/destinations" },
  title: "Điểm đến Việt Nam",
  description:
    "Khám phá điểm đến khắp Việt Nam, xem gợi ý chi tiết và lập lịch trình theo ngày cùng ADORA.",
};

export default function DestinationsPage() {
  return (
    <div className="v2j-page">
      <SiteHeader tone="solid" current="destinations" />
      <main id="main-content" className="overflow-x-clip">
        <NationalDestinationDiscovery />
      </main>
      <SiteFooter />
    </div>
  );
}
