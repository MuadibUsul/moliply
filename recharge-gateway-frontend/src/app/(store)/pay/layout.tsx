import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "订单支付",
  robots: { index: false, follow: false },
};

export default function PayLayout({ children }: { children: React.ReactNode }) {
  return <>{children}</>;
}
