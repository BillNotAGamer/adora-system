import type { Metadata } from "next";
import { Suspense } from "react";

import {
  DestinationDetailSkeleton,
  EditorialDestinationDetail,
} from "@/components/discovery/editorial-destination-detail";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";
import { getDestinationTitle } from "@/lib/destination-metadata";

type PageProps = { params: Promise<{ slug: string }> };

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const { slug } = await params;
  return {
    title: await getDestinationTitle(slug),
    description:
      "Thông tin điểm đến, trải nghiệm gợi ý và cách di chuyển tham khảo từ ADORA.",
  };
}

async function DestinationDetailLoader({ params }: PageProps) {
  const { slug } = await params;
  return <EditorialDestinationDetail slug={slug} />;
}

export default function DestinationDetailPage({ params }: PageProps) {
  return (
    <div className="v2j-page">
      <SiteHeader tone="solid" current="destinations" />
      <main id="main-content" className="min-h-[100dvh] overflow-x-clip">
        <Suspense fallback={<DestinationDetailSkeleton />}>
          <DestinationDetailLoader params={params} />
        </Suspense>
      </main>
      <SiteFooter />
    </div>
  );
}
