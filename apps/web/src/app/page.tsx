import type { Metadata } from "next";
import { connection } from "next/server";
import { Suspense } from "react";

import { CinematicJourneyExperience } from "@/components/creative-lab/cinematic-journey/cinematic-journey-experience";
import { FirstLetterBootScript } from "@/components/entrance/first-letter-boot-script";
import { EDITORIAL_CATALOG_FALLBACK, getHomepageCatalog } from "@/lib/catalog";
import { homepageEditorialPresentation } from "@/lib/catalog-contract";
import { ADORA_HOME_TITLE } from "@/lib/site-brand";

export const metadata: Metadata = {
  alternates: { canonical: "/" },
  title: { absolute: ADORA_HOME_TITLE },
  description:
    "Khám phá điểm đến Việt Nam và bắt đầu lập lịch trình theo ngày cùng ADORA.",
};

function formatDisclosure(source: "live" | "partial" | "fallback") {
  const { destinationName, catalogAvailable } = homepageEditorialPresentation(source);
  return catalogAvailable
    ? `Gợi ý tham khảo cho ${destinationName} · chưa gồm giá bán hay đặt chỗ.`
    : `Gợi ý tham khảo cho ${destinationName} · dữ liệu trực tiếp tạm gián đoạn.`;
}

async function LiveCatalogDisclosure() {
  await connection();
  const catalog = await getHomepageCatalog();

  return <span data-catalog-source={catalog.source}>{formatDisclosure(catalog.source)}</span>;
}

export default function Home() {
  const catalogDisclosure = (
    <Suspense
      fallback={
        <span data-catalog-source={EDITORIAL_CATALOG_FALLBACK.source}>
          {formatDisclosure(EDITORIAL_CATALOG_FALLBACK.source)}
        </span>
      }
    >
      <LiveCatalogDisclosure />
    </Suspense>
  );

  return (
    <>
      <FirstLetterBootScript />
      <CinematicJourneyExperience
        mode="production"
        catalogSource={EDITORIAL_CATALOG_FALLBACK.source}
        catalogDisclosure={catalogDisclosure}
      />
    </>
  );
}
