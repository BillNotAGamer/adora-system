import type { Metadata } from "next";

import { DiscoverySurveyExperience } from "@/components/discover/discovery-survey-experience";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";

export const metadata: Metadata = {
  alternates: { canonical: "/discover" },
  title: "Khám phá hành trình | ADORA",
  description:
    "Khảo sát khám phá 3 bước của ADORA — gợi ý điểm đến từ cơ sở dữ liệu có nguồn, tự chọn hoạt động và khởi tạo hành trình cá nhân hóa.",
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
