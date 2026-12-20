import type { Metadata } from "next";

import { Providers } from "@/app/providers";
import { ADORA_HOME_TITLE } from "@/lib/site-brand";
import { productionWebOrigin } from "@/lib/site-origin";
import "@/app/fonts.css";
import "@/app/globals.css";

export const metadata: Metadata = {
  metadataBase: new URL(productionWebOrigin),
  title: {
    default: ADORA_HOME_TITLE,
    template: "%s | ADORA",
  },
  description:
    "Khám phá điểm đến Việt Nam, chọn trải nghiệm phù hợp và lập lịch trình theo ngày cùng ADORA.",
  openGraph: {
    title: ADORA_HOME_TITLE,
    description:
      "Gợi ý điểm đến Việt Nam và lịch trình theo ngày, gọn rõ và dễ chỉnh sửa.",
    siteName: "ADORA",
    locale: "vi_VN",
    type: "website",
  },
  robots: {
    index: true,
    follow: true,
  },
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="vi" suppressHydrationWarning>
      <body>
        <a
          href="#main-content"
          className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-[100] focus:bg-[var(--adora-ink)] focus:px-4 focus:py-3 focus:text-sm focus:font-semibold focus:text-[var(--adora-paper)]"
        >
          Bỏ qua tới nội dung chính
        </a>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
