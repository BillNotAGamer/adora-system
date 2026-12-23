import type { Metadata } from "next";
import { Suspense } from "react";

import { LiveConciergeExperience } from "@/components/concierge/live-concierge-experience";
import { AtelierRouteWorkspace } from "@/components/planner/atelier-route-workspace";
import { ReferencePlanningWorkspace } from "@/components/planner/reference-planning-workspace";

export const metadata: Metadata = {
  title: { absolute: "Trợ lý ADORA" },
  description:
    "Trò chuyện bằng tiếng Việt để tìm điểm đến và lập lịch trình theo ngày cùng ADORA.",
};

async function PlannerMode({
  searchParams,
}: {
  searchParams: Promise<{ mode?: string }>;
}) {
  const mode = (await searchParams).mode;
  if (mode === "smart") return <ReferencePlanningWorkspace unified />;
  if (mode === "reference") return <ReferencePlanningWorkspace />;
  if (mode === "atelier") return <AtelierRouteWorkspace />;
  return <LiveConciergeExperience variant="page" />;
}

export default function AiPlannerPage(props: {
  searchParams: Promise<{ mode?: string }>;
}) {
  return (
    <Suspense
      fallback={
        <main id="main-content" aria-busy="true">
          <p role="status">Đang mở Trợ lý ADORA…</p>
        </main>
      }
    >
      <PlannerMode {...props} />
    </Suspense>
  );
}
