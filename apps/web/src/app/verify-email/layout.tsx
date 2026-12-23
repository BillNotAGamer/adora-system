import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Xác minh email",
  robots: { index: false, follow: false },
};

export default function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
