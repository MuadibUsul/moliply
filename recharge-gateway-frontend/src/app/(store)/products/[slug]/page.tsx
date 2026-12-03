import type { Metadata } from "next";
import { ProductDetailClient } from "@/components/ProductDetailClient";
import { BRAND } from "@/config/brand";
import { resolveProductImageUrl, ssrFetchProductBySlug } from "@/lib/ssr";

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
      robots: { index: false, follow: true },
    };
  }
  const canonicalUrl = `${BRAND.storeUrl}/products/${encodeURIComponent(product.slug)}`;
  const desc = product.subtitle || product.description.slice(0, 150);
  const productImage = resolveProductImageUrl(product, BRAND.storeUrl);
  const ogBanner = `${BRAND.storeUrl}/opengraph-image`;

  return {
    title: `${product.name} · ¥${product.price}`,
    description: desc,
    keywords: [product.name, product.brand, product.category_label, ...product.tags, BRAND.nameEn, BRAND.companyName],
    alternates: {
      canonical: canonicalUrl,
    },
    openGraph: {
      title: `${product.name} · ¥${product.price} — ${BRAND.nameEn}`,
      description: desc,
      url: canonicalUrl,
      siteName: BRAND.nameEn,
      type: "website",
      locale: "zh_CN",
      images: [
        { url: ogBanner, width: 1200, height: 630, alt: `${product.name} — ${BRAND.nameEn}` },
        { url: productImage, alt: product.name },
      ],
    },
    twitter: {
      card: "summary_large_image",
      title: `${product.name} · ¥${product.price} — ${BRAND.nameEn}`,
      description: desc,
      images: [ogBanner],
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

  const productImage = product ? resolveProductImageUrl(product, BRAND.storeUrl) : `${BRAND.storeUrl}/opengraph-image`;
  const sellerOrg = {
    "@type": "Organization",
    "@id": `${BRAND.storeUrl}/#organization`,
    name: BRAND.nameEn,
    legalName: BRAND.companyName,
  };

  const productJsonLd = product
    ? {
        "@context": "https://schema.org",
        "@type": "Product",
        name: product.name,
        description: product.subtitle || product.description.slice(0, 260),
        image: [productImage, `${BRAND.storeUrl}/opengraph-image`],
        url: canonicalUrl,
        sku: product.slug,
        mpn: product.slug.toUpperCase(),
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
                seller: sellerOrg,
              }
            : {
                "@type": "Offer",
                url: canonicalUrl,
                priceCurrency: "CNY",
                price: (lowPrice || product.price).toFixed(2),
                availability: availabilitySchema,
                seller: sellerOrg,
              },
      }
    : null;

  const breadcrumbJsonLd = product
    ? {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        itemListElement: [
          { "@type": "ListItem", position: 1, name: "首页", item: BRAND.storeUrl },
          { "@type": "ListItem", position: 2, name: "全部商品", item: `${BRAND.storeUrl}/products` },
          { "@type": "ListItem", position: 3, name: product.name, item: canonicalUrl },
        ],
      }
    : null;

  const faqJsonLd =
    product && product.faq && product.faq.length > 0
      ? {
          "@context": "https://schema.org",
          "@type": "FAQPage",
          mainEntity: product.faq.map((item) => ({
            "@type": "Question",
            name: item.q,
            acceptedAnswer: {
              "@type": "Answer",
              text: item.a,
            },
          })),
        }
      : null;

  return (
    <>
      {productJsonLd && (
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify(productJsonLd) }}
        />
      )}
      {breadcrumbJsonLd && (
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify(breadcrumbJsonLd) }}
        />
      )}
      {faqJsonLd && (
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify(faqJsonLd) }}
        />
      )}
      <ProductDetailClient slug={slug} initialProduct={product} />
    </>
  );
}
