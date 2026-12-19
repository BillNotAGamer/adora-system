import { ConciergeTrigger } from "@/components/concierge/concierge-trigger";
import { ArrowUpRight, Info } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { RegionLinks } from "@/components/discovery/region-links";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";
import { TripCard } from "@/components/trips/trip-card";
import { TRIPS } from "@/lib/demo";

export const metadata: Metadata = {
  title: "Chuyến đi mẫu",
  description:
    "Lịch trình Đà Lạt mẫu để tham khảo. Tạo và lưu chuyến đi riêng cùng ADORA.",
};

export default function TripsPage() {
  return (
    <>
      <SiteHeader tone="solid" current="trips" />
      <main id="main-content" className="overflow-x-clip">
        <section className="adora-container pt-12 pb-10 sm:pt-16 lg:pt-20">
          <p className="adora-eyebrow text-[var(--adora-sage)]">Chuyến đi mẫu</p>
          <div className="mt-6 grid gap-8 lg:grid-cols-[minmax(0,1.2fr)_minmax(18rem,.8fr)] lg:items-end lg:gap-16">
            <h1 className="font-editorial max-w-[14ch] text-[clamp(2.8rem,6.5vw,5.8rem)] leading-[0.94] font-medium tracking-[-0.05em] text-balance">
              Lịch trình Đà Lạt để <em className="font-normal text-[var(--adora-sage)]">tham khảo.</em>
            </h1>
            <p className="max-w-md text-sm leading-7 text-[var(--adora-text-secondary)] sm:text-base sm:leading-8">
              Xem cách xếp từng ngày. Muốn tạo và lưu chuyến đi riêng, hãy mở Không gian hành trình.
            </p>
          </div>

          <div
            role="note"
            className="mt-10 flex gap-3 border border-[var(--adora-hairline)] bg-[var(--adora-ivory)] p-4 text-sm leading-6 text-[var(--adora-text-secondary)] sm:p-5"
          >
            <Info className="mt-0.5 size-4 shrink-0 text-[var(--adora-sage)]" aria-hidden="true" />
            <p>
              Thông tin tham khảo, chưa gồm đặt phòng hay đặt vé.
            </p>
          </div>
        </section>

        <section aria-labelledby="library-heading" className="adora-container pb-[var(--adora-section-space)]">
          <h2 id="library-heading" className="text-[0.68rem] font-bold tracking-[0.16em] text-[var(--adora-text-secondary)] uppercase">
            {TRIPS.length} lịch trình mẫu
          </h2>
          <ul className="mt-5 grid gap-6 xl:grid-cols-2">
            {TRIPS.map((trip, index) => (
              <li key={trip.slug}>
                <TripCard trip={trip} eager={index === 0} />
              </li>
            ))}
            <li className="xl:col-span-2">
              <div className="grid gap-4 border border-dashed border-[var(--adora-hairline)] p-6 sm:grid-cols-[1fr_auto] sm:items-center sm:p-8" data-testid="trips-empty-state">
                <div>
                  <h3 className="font-editorial text-2xl tracking-[-0.03em]">Tạo chuyến đi của riêng bạn.</h3>
                  <p className="mt-2 max-w-xl text-sm leading-6 text-[var(--adora-text-secondary)]">
                    Hành trình bạn lưu nằm trong mục Hành trình của tài khoản.
                  </p>
                </div>
                <div className="flex flex-wrap gap-x-6 gap-y-3">
                  <Link href="/journey" className="editorial-link">
                    Tạo hành trình riêng
                    <ArrowUpRight className="size-4" aria-hidden="true" />
                  </Link>
                  <ConciergeTrigger href="/ai-planner" className="editorial-link">
                    Mở Trợ lý ADORA
                    <ArrowUpRight className="size-4" aria-hidden="true" />
                  </ConciergeTrigger>
                </div>
              </div>
            </li>
          </ul>
        </section>

        <RegionLinks heading="Đi vùng khác? Xem điểm tham quan trước" />
      </main>
      <SiteFooter showCta={false} />
    </>
  );
}
