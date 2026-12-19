import type { Metadata } from "next";
import { Suspense } from "react";

import { JourneyWorkspaceSkeleton } from "@/components/journey/personal-journey-workspace";
import { SavedJourneyView } from "@/components/journey/saved-journey-view";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";

export const metadata: Metadata = {
  title: "Hành trình đã lưu",
  description: "Xem lại lịch trình từng ngày, phương tiện mô phỏng và chi phí ước tính đã lưu.",
};

type PageProps = { params: Promise<{ id: string }> };

async function SavedJourneyLoader({ params }: PageProps) {
  const { id } = await params;
  return <SavedJourneyView journeyId={id} />;
}

export default function SavedJourneyPage({ params }: PageProps) {
  return (
    <div className="v2j-page">
      <SiteHeader tone="solid" current="journey" />
      <main id="main-content" className="min-h-[100dvh] overflow-x-clip">
        <Suspense fallback={<JourneyWorkspaceSkeleton label="Đang mở hành trình đã lưu" />}>
          <SavedJourneyLoader params={params} />
        </Suspense>
      </main>
      <SiteFooter />
    </div>
  );
}
