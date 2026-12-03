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

export async function ssrFetchInitialCatalog(
  revalidateSec = 30,
  category = "",
  pageSize = 24,
): Promise<ProductsResponse | null> {
  try {
    const qs = new URLSearchParams({ sort: "default", page_size: String(pageSize) });
    if (category) qs.set("category", category);
    const res = await fetch(`${getSsrApiOrigin()}/api/v1/store/products?${qs.toString()}`, {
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

export function resolveProductImageUrl(
  product: Pick<Product, "slug" | "name" | "brand" | "logo_key">,
  storeUrl: string,
): string {
  const base = storeUrl.replace(/\/$/, "");
  const hay = `${product.logo_key || ""} ${product.brand || ""} ${product.slug || ""} ${product.name || ""}`.toLowerCase();
  if (hay.includes("claude") || hay.includes("anthropic")) return `${base}/characters/claude.webp`;
  if (hay.includes("gpt") || hay.includes("openai") || hay.includes("codex")) return `${base}/characters/gpt.webp`;
  if (hay.includes("gemini") || hay.includes("google")) return `${base}/characters/gemini.webp`;
  if (hay.includes("deepseek")) return `${base}/characters/deepseek.webp`;
  if (hay.includes("grok") || hay.includes("xai")) return `${base}/characters/grok.webp`;
  if (hay.includes("qwen")) return `${base}/characters/qwen.webp`;
  if (hay.includes("kimi") || hay.includes("moonshot")) return `${base}/characters/kimi.webp`;
  if (hay.includes("glm") || hay.includes("zhipu")) return `${base}/characters/glm.webp`;
  return `${base}/characters/hero-banner.webp`;
}
