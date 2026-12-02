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
};

export default async function ProductsPage() {
  const initialData = await ssrFetchInitialCatalog(30);
  return <ProductsCatalogClient initialData={initialData} />;
}
