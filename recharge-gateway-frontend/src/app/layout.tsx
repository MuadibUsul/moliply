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
        <link
          rel="preload"
          href="/fonts/noto-serif-sc-600-subset.woff2"
          as="font"
          type="font/woff2"
          crossOrigin="anonymous"
        />
        <link
          rel="preload"
          href="/fonts/outfit-latin.woff2"
          as="font"
          type="font/woff2"
          crossOrigin="anonymous"
        />
        <link
          rel="preload"
          href="/fonts/instrument-serif-400.woff2"
          as="font"
          type="font/woff2"
          crossOrigin="anonymous"
        />
        <link
          rel="preload"
          href="/characters/hero-banner.webp"
          as="image"
          type="image/webp"
        />
      </head>
      <body>{children}</body>
    </html>
  );
}
