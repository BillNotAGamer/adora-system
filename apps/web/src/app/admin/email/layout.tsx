import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Quản trị · Email giao dịch",
  robots: { index: false, follow: false },
};

export default function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
