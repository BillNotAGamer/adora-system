import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Quản trị · Nguồn dữ liệu",
  robots: { index: false, follow: false },
};

export default function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
