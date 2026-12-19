import type { Metadata } from "next";

export const metadata: Metadata = {
  title: { default: "Báo giá và thanh toán", template: "%s · ADORA" },
  robots: { index: false, follow: false },
};

export default function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
