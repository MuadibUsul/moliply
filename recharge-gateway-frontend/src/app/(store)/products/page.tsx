import type { Metadata } from "next";
import { Suspense } from "react";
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

  return (
    <Suspense
      fallback={
        <div className="container-page pb-16 pt-28">
          <div className="skeleton h-10 w-72" />
          <div className="mt-8 grid gap-4 md:grid-cols-3">
            {Array.from({ length: 6 }).map((_, index) => (
              <div key={index} className="surface min-h-[210px] p-5">
                <div className="skeleton h-14 w-14" />
                <div className="skeleton mt-5 h-4 w-28" />
              </div>
            ))}
          </div>
        </div>
      }
    >
      <ProductsCatalogClient initialData={initialData} />
    </Suspense>
  );
}
