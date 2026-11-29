import type { Metadata } from "next";
import { Suspense } from "react";

import { AtelierRouteWorkspace } from "@/components/planner/atelier-route-workspace";
import { ReferencePlanningWorkspace } from "@/components/planner/reference-planning-workspace";

export const metadata: Metadata = {
  title: "Personal Journey Atelier",
  description:
    "Không gian thiết kế hành trình cá nhân hoá của ADORA với kịch bản minh hoạ cho Đà Lạt và ước tính chi phí VND minh bạch.",
};

async function PlannerMode({ searchParams }: {
  searchParams: Promise<{ mode?: string }>
}) {
  const mode = (await searchParams).mode;
  if (mode === "smart") return <ReferencePlanningWorkspace unified />;
  if (mode === "reference") return <ReferencePlanningWorkspace />;
  return <AtelierRouteWorkspace />;
}

export default function AiPlannerPage(props: { searchParams: Promise<{ mode?: string }> }) {
  return <Suspense fallback={<main id="main-content" aria-busy="true"><p role="status">Đang mở Personal Journey Atelier…</p></main>}>
    <PlannerMode {...props} />
  </Suspense>;
}
