import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Quản trị · Nội dung điểm đến",
  robots: { index: false, follow: false },
};

export default function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
