import type { Product, ProductsResponse } from "@/lib/types";

export function getSsrApiOrigin(): string {
  const ssrKey = "SSR_PREFETCH_ORIGIN";
  const proxyKey = "API_PROXY_TARGET";
  return (
    process.env[ssrKey] ||
    process.env[proxyKey] ||
    "http://api:8000"
  ).replace(/\/$/, "");
}

export async function ssrFetchInitialCatalog(revalidateSec = 30): Promise<ProductsResponse | null> {
  try {
    const res = await fetch(`${getSsrApiOrigin()}/api/v1/store/products?sort=default&page_size=24`, {
      next: { revalidate: revalidateSec },
      signal: AbortSignal.timeout(3500),
    });
    if (!res.ok) return null;
    return (await res.json()) as ProductsResponse;
  } catch {
    return null;
  }
}

export async function ssrFetchProductBySlug(slug: string, revalidateSec = 30): Promise<Product | null> {
  if (!slug) return null;
  try {
    const res = await fetch(`${getSsrApiOrigin()}/api/v1/store/products/${encodeURIComponent(slug)}`, {
      next: { revalidate: revalidateSec },
      signal: AbortSignal.timeout(3500),
    });
    if (!res.ok) return null;
    const data = (await res.json()) as { product?: Product };
    return data.product ?? null;
  } catch {
    return null;
  }
}
