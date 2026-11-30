import type { Metadata } from "next";
import { Suspense } from "react";

import { PersonalJourneyWorkspace } from "@/components/journey/personal-journey-workspace";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";

export const metadata: Metadata = {
  title: "Không gian Hành trình Cá nhân · ADORA",
  description:
    "Hồ sơ hành trình tương tác đồng bộ hai chiều với AI Travel Concierge: lịch trình theo ngày, phương tiện mô phỏng, khu vực lưu trú và ngân sách minh bạch.",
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
      <main id="main-content" className="overflow-x-clip">
        <Suspense
          fallback={
            <div className="v2j-shell" style={{ paddingTop: "3rem" }}>
              <div className="v2j-card">
                <p style={{ margin: 0, color: "var(--v2j-ink-soft)" }}>
                  Đang mở Không gian Hành trình Cá nhân ADORA…
                </p>
              </div>
            </div>
          }
        >
          <JourneyWorkspaceLoader params={params} />
        </Suspense>
      </main>
      <SiteFooter />
    </div>
  );
}
