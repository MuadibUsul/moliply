import type { MetadataRoute } from "next";
import { GUIDES } from "@/config/guides";
import { getSsrApiOrigin } from "@/lib/ssr";
import type { ProductsResponse } from "@/lib/types";

export const revalidate = 300;

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const baseKey = "NEXT_PUBLIC_STORE_URL";
  const base = (process.env[baseKey] || "https://moliply.shop").replace(/\/$/, "");
  // Align lastModified to UTC calendar day so crawlers trust real daily freshness without per-request jitter
  const todayIso = new Date().toISOString().slice(0, 10);

  const staticRoutes: MetadataRoute.Sitemap = [
    { url: `${base}/`, lastModified: todayIso, changeFrequency: "daily", priority: 1.0 },
    { url: `${base}/products`, lastModified: todayIso, changeFrequency: "daily", priority: 0.95 },
    { url: `${base}/products/category/ai-membership`, lastModified: todayIso, changeFrequency: "daily", priority: 0.9 },
    { url: `${base}/products/category/software`, lastModified: todayIso, changeFrequency: "daily", priority: 0.88 },
    { url: `${base}/products/category/digital`, lastModified: todayIso, changeFrequency: "daily", priority: 0.88 },
    { url: `${base}/redeem`, lastModified: todayIso, changeFrequency: "weekly", priority: 0.85 },
    { url: `${base}/guides`, lastModified: todayIso, changeFrequency: "weekly", priority: 0.85 },
    ...GUIDES.map((g) => ({
      url: `${base}/guides/${g.slug}`,
      lastModified: g.updatedAt,
      changeFrequency: "weekly" as const,
      priority: 0.8,
    })),
    { url: `${base}/help`, lastModified: todayIso, changeFrequency: "weekly", priority: 0.75 },
    { url: `${base}/status`, lastModified: todayIso, changeFrequency: "hourly", priority: 0.65 },
  ];

  try {
    const res = await fetch(`${getSsrApiOrigin()}/api/v1/store/products?sort=default&page_size=48`, {
      next: { revalidate: 300 },
      signal: AbortSignal.timeout(4000),
    });
    if (res.ok) {
      const data = (await res.json()) as ProductsResponse;
      const productRoutes: MetadataRoute.Sitemap = (data.items || [])
        .filter((item) => item.active && item.slug)
        .map((item) => ({
          url: `${base}/products/${encodeURIComponent(item.slug)}`,
          lastModified: todayIso,
          changeFrequency: "daily",
          priority: 0.82,
        }));
      return [...staticRoutes, ...productRoutes];
    }
  } catch {
    // Fallback to static routes when backend is temporarily unreachable
  }

  return staticRoutes;
}
