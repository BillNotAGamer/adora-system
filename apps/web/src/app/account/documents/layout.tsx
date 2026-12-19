import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Hồ sơ của tôi",
  robots: { index: false, follow: false },
};

export default function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
