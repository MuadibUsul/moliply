import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "购物车结算",
  robots: { index: false, follow: false },
};

export default function CheckoutLayout({ children }: { children: React.ReactNode }) {
  return <>{children}</>;
}
