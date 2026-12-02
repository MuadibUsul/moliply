import type { Metadata, Viewport } from "next";
import "./globals.css";
import { BRAND } from "@/config/brand";

export const metadata: Metadata = {
  metadataBase: new URL(BRAND.storeUrl),
  title: {
    default: `${BRAND.nameEn} — ${BRAND.subtitle}`,
    template: `%s — ${BRAND.nameEn}`,
  },
  description: BRAND.description,
  keywords: [
    "MOLIPLY",
    "AI 会员",
    "软件订阅",
    "数字商品",
    "ChatGPT Plus",
    "Claude Pro",
    "API 网关",
    "自助充能",
  ],
  applicationName: BRAND.nameEn,
  authors: [{ name: BRAND.nameEn }],
  openGraph: {
    title: `${BRAND.nameEn} — ${BRAND.subtitle}`,
    description: BRAND.description,
    siteName: BRAND.nameEn,
    type: "website",
    locale: "zh_CN",
  },
  robots: { index: true, follow: true },
};

export const viewport: Viewport = {
  themeColor: "#E6F4F9",
  colorScheme: "light dark",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN" data-theme="light" suppressHydrationWarning>
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          href="https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&family=JetBrains+Mono:wght@400;500&family=Noto+Sans+SC:wght@400;500;600&family=Noto+Serif+SC:wght@500;600;700&family=Outfit:wght@300;400;500;600&display=swap"
          rel="stylesheet"
        />
      </head>
      <body>{children}</body>
    </html>
  );
}
