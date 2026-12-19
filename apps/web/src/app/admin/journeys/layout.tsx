import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Quản trị · Hành trình khách",
  robots: { index: false, follow: false },
};

export default function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
