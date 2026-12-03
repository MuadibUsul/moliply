import { BRAND } from "@/config/brand";
import { ssrFetchInitialCatalog, ssrFetchProductBySlug } from "@/lib/ssr";

export const revalidate = 300;

export async function GET() {
  const catalog = await ssrFetchInitialCatalog(300, "", 48);
  const items = (catalog?.items || []).filter((p) => p.active);
  const detailed = await Promise.all(
    items.slice(0, 24).map(async (item) => (await ssrFetchProductBySlug(item.slug, 300)) || item),
  );

  const blocks = detailed.map((p) => {
    const variants = (p.variants || []).map((v) => `${v.label}: ¥${v.price.toFixed(2)}`).join(" | ");
    const steps = (p.usage_steps || []).map((s, idx) => `  ${idx + 1}. ${s}`).join("\n");
    const faqs = (p.faq || []).map((f) => `  - **Q: ${f.q}**\n    A: ${f.a}`).join("\n");
    return [
      `### ${p.name} (\`${p.slug}\`)`,
      `- URL: ${BRAND.storeUrl}/products/${encodeURIComponent(p.slug)}`,
      `- Category: ${p.category_label} | Brand: ${p.brand || BRAND.nameEn}`,
      `- Base Price: ¥${p.price.toFixed(2)} CNY${variants ? ` (${variants})` : ""}`,
      `- Delivery Mode: ${p.delivery_type === "ACTIVATION_CODE" ? "MOLI 一次性免密激活码" : "独立成品号 / 自动发卡"}`,
      `- Availability: ${p.purchasable === false ? "OutOfStock (补货中)" : "InStock (24H 自动发货)"}`,
      `- Summary: ${p.subtitle || p.description.slice(0, 200)}`,
      `- Warranty: ${p.warranty || "按商品说明享受质保服务"}`,
      ...(steps ? ["- Usage Steps:", steps] : []),
      ...(faqs ? ["- Product FAQs:", faqs] : []),
    ].join("\n");
  });

  const md = [
    `# ${BRAND.nameEn} — Complete Storefront & Fulfillment Reference (llms-full.txt)`,
    "",
    `Operated by **${BRAND.companyName}**. Canonical Storefront: ${BRAND.storeUrl} | Unified AI API Gateway: ${BRAND.gatewayUrl}`,
    "",
    "## 1. Platform Overview & Security Guarantees",
    "- **Zero-Password Recharge (`/redeem`)**: Customers never share plaintext OpenAI or Anthropic passwords. Session JSON / sessionKey payloads are encrypted with AES-256-GCM and purged within 5 minutes of task completion.",
    "- **Zero-Loss Failure Recovery**: Recoverable upstream network timeouts automatically unlock the `MOLI-XXXX-XXXX-XXXX` activation code so the buyer can retry immediately at zero cost.",
    "- **Zero-Loss Non-VoIP SMS Verification**: Powered by US physical mobile carriers (Hero-SMS / SMSPool / 5sim failover). If no OTP arrives within 120 seconds, the upstream lease is cancelled and the code returns to `UNUSED`.",
    "- **Supported Payment Methods**: WeChat Pay V3 Native, Alipay Official, Stripe Checkout (Visa / MasterCard / Apple Pay in USD), and Direct On-Chain / Gateway USDT.",
    "- **Warranty Formula**: 30-day pro-rata warranty on dedicated accounts (`Remaining Value = Order Amount × (30 - Used Days) / 30`).",
    "",
    "## 2. Complete Active Product Catalog & Specifications",
    ...(blocks.length > 0 ? blocks : ["No active products returned at build time; query https://moliply.shop/products."]),
    "",
    "## 3. Related AI API Gateway Documentation",
    `- For direct OpenAI / Anthropic / Gemini SDK pass-through and per-million-token pricing with 0.1× Prompt Caching, fetch: ${BRAND.gatewayUrl}/llms-full.txt`,
    "",
  ].join("\n\n");

  return new Response(md, {
    status: 200,
    headers: {
      "Content-Type": "text/markdown; charset=utf-8",
      "Cache-Control": "public, max-age=300, stale-while-revalidate=600",
    },
  });
}
