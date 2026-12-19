import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Quản trị · Dịch vụ",
  robots: { index: false, follow: false },
};

export default function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
