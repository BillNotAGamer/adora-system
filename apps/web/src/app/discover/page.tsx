import type { Metadata } from "next";

import { DiscoverySurveyExperience } from "@/components/discover/discovery-survey-experience";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";

export const metadata: Metadata = {
  alternates: { canonical: "/discover" },
  title: "Khám phá hành trình | ADORA",
  description:
    "Trả lời vài câu hỏi để nhận gợi ý điểm đến, tự chọn hoạt động và tạo lịch trình cùng ADORA.",
};

export default function DiscoverPage() {
  return (
    <>
      <SiteHeader tone="solid" current="discover" />
      <main id="main-content">
        <DiscoverySurveyExperience />
      </main>
      <SiteFooter />
    </>
  );
}
