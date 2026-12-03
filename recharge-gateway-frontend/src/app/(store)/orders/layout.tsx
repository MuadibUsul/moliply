import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "我的订单",
  robots: { index: false, follow: false },
};

export default function OrdersLayout({ children }: { children: React.ReactNode }) {
  return <>{children}</>;
}
