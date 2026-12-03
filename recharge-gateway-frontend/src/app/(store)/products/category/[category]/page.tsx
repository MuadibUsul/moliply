import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { ProductsCatalogClient } from "@/components/ProductsCatalogClient";
import { BRAND } from "@/config/brand";
import { ssrFetchInitialCatalog } from "@/lib/ssr";

export const revalidate = 30;

const CATEGORY_MAP: Record<
  string,
  {
    apiCategory: string;
    title: string;
    heading: string;
    subtitle: string;
    description: string;
  }
> = {
  "ai-membership": {
    apiCategory: "AI_MEMBERSHIP",
    title: "AI 会员订阅与独享成品号 · ChatGPT Plus / Claude Pro / Gemini",
    heading: "AI 会员与独享账号.",
    subtitle: "ChatGPT Plus/Pro、Claude Pro、Gemini 订阅代充与高权重独享成品号，24 小时自动交付。",
    description:
      "选购 ChatGPT Plus/Pro 免密自助充能激活码、Claude Pro 独享高权重成品号与 Google Gemini 会员，支持微信、支付宝、Stripe 与 USDT 结算。",
  },
  software: {
    apiCategory: "SOFTWARE",
    title: "软件订阅与生产力工具 · Cursor / 开发与设计工具",
    heading: "软件订阅与开发工具.",
    subtitle: "面向开发者与创作者的正版软件订阅及高频 AI 编程工具权益。",
    description:
      "MOLIPLY 正版软件订阅与 AI 编程开发工具专区，24 小时自动发货，订单与核销进度实时可查。",
  },
  digital: {
    apiCategory: "DIGITAL",
    title: "数字商品、API 算力额度与海外 Non-VoIP 接码",
    heading: "数字商品与 API 算力.",
    subtitle: "统一多模型 API 算力额度包、MOLI 激活码与海外实体卡自助接码服务。",
    description:
      "一站式获取 MOLIPLY.COM 统一 AI API 网关算力额度（支持 Claude / GPT / Gemini / DeepSeek 0.1× 缓存计费）及海外 Non-VoIP 实体号接码核销。",
  },
};

export function generateStaticParams() {
  return Object.keys(CATEGORY_MAP).map((category) => ({ category }));
}

type Props = {
  params: Promise<{ category: string }>;
};

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { category } = await params;
  const meta = CATEGORY_MAP[category.toLowerCase()];
  if (!meta) return { title: "分类目录" };
  const canonical = `${BRAND.storeUrl}/products/category/${category.toLowerCase()}`;
  return {
    title: meta.title,
    description: meta.description,
    alternates: { canonical },
    openGraph: {
      title: `${meta.title} — ${BRAND.nameEn}`,
      description: meta.description,
      url: canonical,
      siteName: BRAND.nameEn,
      type: "website",
      locale: "zh_CN",
      images: [{ url: "/opengraph-image", width: 1200, height: 630, alt: meta.title }],
    },
  };
}

export default async function CategoryLandingPage({ params }: Props) {
  const { category } = await params;
  const slug = category.toLowerCase();
  const cfg = CATEGORY_MAP[slug];
  if (!cfg) notFound();

  const initialData = await ssrFetchInitialCatalog(30, cfg.apiCategory, 24);
  const items = initialData?.items || [];
  const canonical = `${BRAND.storeUrl}/products/category/${slug}`;

  const itemListJsonLd = {
    "@context": "https://schema.org",
    "@type": "ItemList",
    name: cfg.title,
    numberOfItems: items.length,
    itemListElement: items.map((item, idx) => ({
      "@type": "ListItem",
      position: idx + 1,
      url: `${BRAND.storeUrl}/products/${encodeURIComponent(item.slug)}`,
      name: item.name,
    })),
  };

  const breadcrumbJsonLd = {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: [
      { "@type": "ListItem", position: 1, name: "首页", item: BRAND.storeUrl },
      { "@type": "ListItem", position: 2, name: "全部商品", item: `${BRAND.storeUrl}/products` },
      { "@type": "ListItem", position: 3, name: cfg.heading.replace(/\.$/, ""), item: canonical },
    ],
  };

  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(itemListJsonLd) }}
      />
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(breadcrumbJsonLd) }}
      />
      <ProductsCatalogClient
        initialData={initialData}
        initialCategory={cfg.apiCategory}
        headingTitle={cfg.heading}
        headingSubtitle={cfg.subtitle}
      />
    </>
  );
}
