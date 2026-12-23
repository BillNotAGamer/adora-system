import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Quản trị · Kho tri thức",
  robots: { index: false, follow: false },
};

export default function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
