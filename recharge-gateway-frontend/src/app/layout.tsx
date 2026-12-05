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
  authors: [{ name: BRAND.companyName }],
  creator: BRAND.companyName,
  publisher: BRAND.companyName,
  openGraph: {
    title: `${BRAND.nameEn} — ${BRAND.subtitle}`,
    description: BRAND.description,
    url: BRAND.storeUrl,
    siteName: BRAND.nameEn,
    type: "website",
    locale: "zh_CN",
  },
  twitter: {
    card: "summary_large_image",
    title: `${BRAND.nameEn} — ${BRAND.subtitle}`,
    description: BRAND.description,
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
        <script
          dangerouslySetInnerHTML={{
            __html:
              "try{var t=localStorage.getItem('moli_theme');if(t==='dark')document.documentElement.setAttribute('data-theme','dark')}catch(e){}",
          }}
        />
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
          rel="alternate"
          type="text/markdown"
          href="/llms.txt"
          title="MOLIPLY LLMs Context"
        />
        <link
          rel="alternate"
          type="text/markdown"
          href="/llms-full.txt"
          title="MOLIPLY Full Catalog & Fulfillment Context"
        />
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{
            __html: JSON.stringify({
              "@context": "https://schema.org",
              "@type": "Organization",
              "@id": `${BRAND.storeUrl}/#organization`,
              name: BRAND.nameEn,
              legalName: BRAND.companyName,
              url: BRAND.storeUrl,
              logo: `${BRAND.storeUrl}/icon.svg`,
              sameAs: [BRAND.gatewayUrl, "https://github.com/MuadibUsul"],
            }),
          }}
        />
      </head>
      <body>{children}</body>
    </html>
  );
}
