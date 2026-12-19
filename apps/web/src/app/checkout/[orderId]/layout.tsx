import type { Metadata } from "next";

export const metadata: Metadata = {
  title: { default: "Thanh toán đơn hàng", template: "%s · ADORA" },
  robots: { index: false, follow: false },
};

export default function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
