import type { MetadataRoute } from "next";
import { getSsrApiOrigin } from "@/lib/ssr";
import type { ProductsResponse } from "@/lib/types";

export const revalidate = 300;

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const baseKey = "NEXT_PUBLIC_STORE_URL";
  const base = (process.env[baseKey] || "https://moliply.shop").replace(/\/$/, "");
  const now = new Date();

  const staticRoutes: MetadataRoute.Sitemap = [
    { url: `${base}/`, lastModified: now, changeFrequency: "daily", priority: 1 },
    { url: `${base}/products`, lastModified: now, changeFrequency: "daily", priority: 0.9 },
    { url: `${base}/redeem`, lastModified: now, changeFrequency: "weekly", priority: 0.85 },
    { url: `${base}/status`, lastModified: now, changeFrequency: "hourly", priority: 0.7 },
    { url: `${base}/help`, lastModified: now, changeFrequency: "weekly", priority: 0.6 },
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
          lastModified: now,
          changeFrequency: "daily",
          priority: 0.8,
        }));
      return [...staticRoutes, ...productRoutes];
    }
  } catch {
    // Fallback to static routes when backend is temporarily unreachable
  }

  return staticRoutes;
}
