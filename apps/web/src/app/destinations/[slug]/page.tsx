import type { Metadata } from "next";
import { Suspense } from "react";

import { EditorialDestinationDetail } from "@/components/discovery/editorial-destination-detail";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";

export const metadata: Metadata = {
  title: "Hồ sơ Điểm đến · ADORA",
  description:
    "Hồ sơ điểm đến biên tập có nguồn đối chiếu từ danh mục 170 tham chiếu địa lý quốc gia ADORA.",
};

type PageProps = { params: Promise<{ slug: string }> };

async function DestinationDetailLoader({ params }: PageProps) {
  const { slug } = await params;
  return <EditorialDestinationDetail slug={slug} />;
}

export default function DestinationDetailPage({ params }: PageProps) {
  return (
    <div className="v2j-page">
      <SiteHeader tone="solid" current="destinations" />
      <main id="main-content" className="overflow-x-clip">
        <Suspense
          fallback={
            <div className="v2j-shell" style={{ paddingTop: "3rem" }}>
              <div className="v2j-card">
                <p style={{ margin: 0, color: "var(--v2j-ink-soft)" }}>
                  Đang mở hồ sơ điểm đến ADORA…
                </p>
              </div>
            </div>
          }
        >
          <DestinationDetailLoader params={params} />
        </Suspense>
      </main>
      <SiteFooter />
    </div>
  );
}
