import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Quản trị · Nhật ký kiểm toán",
  robots: { index: false, follow: false },
};

export default function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
