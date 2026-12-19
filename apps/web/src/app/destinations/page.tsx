import type { Metadata } from "next";

import { NationalDestinationDiscovery } from "@/components/discovery/national-destination-discovery";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";

export const metadata: Metadata = {
  alternates: { canonical: "/destinations" },
  title: "Điểm đến Việt Nam",
  description:
    "Khám phá các tham chiếu địa lý trên 34 tỉnh/thành cùng 3 cụm hỗ trợ ghép lịch trình chi tiết và AI Travel Concierge của ADORA.",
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
