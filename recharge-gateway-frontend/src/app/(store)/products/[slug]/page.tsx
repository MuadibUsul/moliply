import type { Metadata } from "next";
import { ProductDetailClient } from "@/components/ProductDetailClient";
import { BRAND } from "@/config/brand";
import { ssrFetchProductBySlug } from "@/lib/ssr";

export const revalidate = 30;

type PageProps = {
  params: Promise<{ slug: string }>;
};

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const { slug } = await params;
  const product = await ssrFetchProductBySlug(slug, 30);
  if (!product) {
    return {
      title: "商品详情",
    };
  }
  const canonicalUrl = `${BRAND.storeUrl}/products/${encodeURIComponent(product.slug)}`;
  const desc = product.subtitle || product.description.slice(0, 140);
  return {
    title: `${product.name} · ¥${product.price}`,
    description: desc,
    keywords: [product.name, product.brand, product.category_label, ...product.tags, "MOLIPLY"],
    alternates: {
      canonical: canonicalUrl,
    },
    openGraph: {
      title: `${product.name} — ${BRAND.nameEn}`,
      description: desc,
      url: canonicalUrl,
      siteName: BRAND.nameEn,
      type: "website",
      locale: "zh_CN",
    },
  };
}

export default async function ProductDetailPage({ params }: PageProps) {
  const { slug } = await params;
  const product = await ssrFetchProductBySlug(slug, 30);

  const canonicalUrl = `${BRAND.storeUrl}/products/${encodeURIComponent(product?.slug || slug)}`;
  const prices = product?.variants?.length ? product.variants.map((v) => v.price) : product ? [product.price] : [];
  const lowPrice = prices.length ? Math.min(...prices) : 0;
  const highPrice = prices.length ? Math.max(...prices) : 0;
  const availabilitySchema =
    product?.purchasable === false
      ? "https://schema.org/OutOfStock"
      : product?.availability === "BACKORDER"
        ? "https://schema.org/BackOrder"
        : "https://schema.org/InStock";

  const jsonLd = product
    ? {
        "@context": "https://schema.org",
        "@type": "Product",
        name: product.name,
        description: product.subtitle || product.description.slice(0, 220),
        sku: product.slug,
        category: product.category_label,
        brand: {
          "@type": "Brand",
          name: product.brand || BRAND.nameEn,
        },
        offers:
          prices.length > 1 && lowPrice !== highPrice
            ? {
                "@type": "AggregateOffer",
                url: canonicalUrl,
                priceCurrency: "CNY",
                lowPrice: lowPrice.toFixed(2),
                highPrice: highPrice.toFixed(2),
                offerCount: prices.length,
                availability: availabilitySchema,
                seller: { "@type": "Organization", name: BRAND.nameEn },
              }
            : {
                "@type": "Offer",
                url: canonicalUrl,
                priceCurrency: "CNY",
                price: (lowPrice || product.price).toFixed(2),
                availability: availabilitySchema,
                seller: { "@type": "Organization", name: BRAND.nameEn },
              },
      }
    : null;

  return (
    <>
      {jsonLd && (
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd) }}
        />
      )}
      <ProductDetailClient slug={slug} initialProduct={product} />
    </>
  );
}
