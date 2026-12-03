import type { Metadata } from "next";
import { ProductsCatalogClient } from "@/components/ProductsCatalogClient";
import { BRAND } from "@/config/brand";
import { ssrFetchInitialCatalog } from "@/lib/ssr";

export const revalidate = 30;

export const metadata: Metadata = {
  title: "全部商品 · AI 会员与 API 算力额度",
  description: "浏览 MOLIPLY 全系 ChatGPT Plus/Pro、Claude Pro/Max、Gemini、Cursor 与统一 API 网关算力额度，24 小时自动发货。",
  alternates: {
    canonical: `${BRAND.storeUrl}/products`,
  },
  openGraph: {
    title: `全部商品 · AI 会员与 API 算力额度 — ${BRAND.nameEn}`,
    description: "ChatGPT Plus/Pro、Claude Pro、Gemini、Cursor 订阅与统一 API 额度，24 小时自动交付。",
    url: `${BRAND.storeUrl}/products`,
    siteName: BRAND.nameEn,
    type: "website",
    locale: "zh_CN",
    images: [{ url: "/opengraph-image", width: 1200, height: 630, alt: "MOLIPLY 全部商品" }],
  },
};

export default async function ProductsPage() {
  const initialData = await ssrFetchInitialCatalog(30);
  const items = initialData?.items || [];
  const itemListJsonLd = {
    "@context": "https://schema.org",
    "@type": "ItemList",
    name: "MOLIPLY 数字商品与 AI 会员目录",
    numberOfItems: items.length,
    itemListElement: items.map((item, idx) => ({
      "@type": "ListItem",
      position: idx + 1,
      url: `${BRAND.storeUrl}/products/${encodeURIComponent(item.slug)}`,
      name: item.name,
    })),
  };

  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(itemListJsonLd) }}
      />
      <ProductsCatalogClient initialData={initialData} />
    </>
  );
}
