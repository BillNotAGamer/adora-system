import type { Metadata } from "next";
import { Suspense } from "react";

import {
  JourneyWorkspaceSkeleton,
  PersonalJourneyWorkspace,
} from "@/components/journey/personal-journey-workspace";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";

export const metadata: Metadata = {
  title: "Không gian hành trình",
  description:
    "Xem và chỉnh lịch trình theo ngày, phương tiện mô phỏng, khu vực lưu trú và ngân sách cùng Trợ lý ADORA.",
};

type PageProps = { params: Promise<{ id: string }> };

async function JourneyWorkspaceLoader({ params }: PageProps) {
  const { id } = await params;
  return <PersonalJourneyWorkspace conversationId={id} />;
}

export default function JourneyWorkspaceDetailPage({ params }: PageProps) {
  return (
    <div className="v2j-page">
      <SiteHeader tone="solid" current="journey" />
      <main id="main-content" className="min-h-[100dvh] overflow-x-clip">
        <Suspense fallback={<JourneyWorkspaceSkeleton />}>
          <JourneyWorkspaceLoader params={params} />
        </Suspense>
      </main>
      <SiteFooter />
    </div>
  );
}
