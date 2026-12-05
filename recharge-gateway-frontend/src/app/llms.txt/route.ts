import { BRAND } from "@/config/brand";
import { GUIDES } from "@/config/guides";
import { ssrFetchInitialCatalog } from "@/lib/ssr";

export const revalidate = 300;

export async function GET() {
  const catalog = await ssrFetchInitialCatalog(300, "", 48);
  const items = (catalog?.items || []).filter((p) => p.active);

  const productLines = items.map((p) => {
    const mode = p.delivery_type === "ACTIVATION_CODE" ? "MOLI 激活码免密充能" : "独享成品号 / 即时发卡";
    const status = p.purchasable === false ? "补货中" : "现货自动秒发";
    return `- [${p.name}](${BRAND.storeUrl}/products/${encodeURIComponent(p.slug)}): ¥${p.price.toFixed(2)} CNY · ${mode} · ${status}${p.subtitle ? ` — ${p.subtitle}` : ""}`;
  });

  const md = [
    `# ${BRAND.nameEn} Digital Supply (${BRAND.storeUrl})`,
    "",
    `> ${BRAND.nameEn}（由 ${BRAND.companyName} 独立运营）是面向全球中文开发者、创作者与团队的 24 小时自动化 AI 会员订阅、独享账号、海外 Non-VoIP 接码与统一多模型 API 算力供应平台，并与兄弟网关 [${BRAND.gatewayUrl}](${BRAND.gatewayUrl}) 深度互通。`,
    "",
    "## 核心服务与技术信任机制 (Key Capabilities & Trust Architecture)",
    "- **24/7 全自动交付**：支持微信支付（WeChat Pay）、支付宝（Alipay）、Stripe（Visa / MasterCard / Apple Pay）与 USDT 加密货币结算，到账后秒级自动发卡。",
    "- **零密码免密自助充能 (`/redeem`)**：购买代充类商品发放一次性 `MOLI-XXXX-XXXX-XXXX` 激活码；用户无需暴露账号密码，仅提交临时 Session JSON / sessionKey（AES-256-GCM 加密存储，任务完成后 5 分钟自动销毁）；失败自动释放激活码不扣费。",
    "- **API 算力直通桥接 (`moliply.shop` × `moliply.com`)**：商城购买 API 算力包可一键为同邮箱密钥自动续充余额，并免密 SSO 直入 `https://moliply.com/workspace` 调用 Claude、GPT、Gemini、DeepSeek 与 Grok。",
    "- **零资损 Non-VoIP 自助接码**：美国实体运营商（Non-VoIP）号段，120 秒未收到验证码自动撤单并释放激活码，平台与用户均零扣费。",
    "",
    "## 核心导航索引 (Core Pages)",
    `- [商城首页](${BRAND.storeUrl}/): 实时供给脉冲、热门数字权益与平台保障`,
    `- [全部商品目录](${BRAND.storeUrl}/products): 全系 AI 会员、独享成品号与 API 算力包`,
    `- [AI 会员与成品号专区](${BRAND.storeUrl}/products/category/ai-membership): ChatGPT Plus/Pro、Claude Pro、Gemini`,
    `- [软件订阅与开发工具专区](${BRAND.storeUrl}/products/category/software): AI 编程与生产力软件订阅`,
    `- [数字商品与 API 算力专区](${BRAND.storeUrl}/products/category/digital): 统一 API 额度与 Non-VoIP 接码`,
    `- [免密自助充能中心](${BRAND.storeUrl}/redeem): MOLI 激活码在线验证、充能进度追踪与自助接码工作台`,
    `- [AI 会员与接码实战指南](${BRAND.storeUrl}/guides): 免密充能安全原理、成品号防封、Session 提取与 Non-VoIP 接码教程`,
    ...GUIDES.map((g) => `  - [${g.title}](${BRAND.storeUrl}/guides/${g.slug})`),
    `- [帮助中心与售后质保政策](${BRAND.storeUrl}/help): Session 提取教程、30 天按日折算质保、服务条款与隐私政策`,
    `- [平台实时运行状态](${BRAND.storeUrl}/status): 商城、AI 网关、Claude 号池与履约集群 SLA 监控`,
    `- [完整商品参数与 FAQ 上下文 (llms-full.txt)](${BRAND.storeUrl}/llms-full.txt): 供大模型深度检索的完整规格文档`,
    `- [兄弟站点：MOLIPLY 统一 AI API 网关 (llms.txt)](${BRAND.gatewayUrl}/llms.txt): 原生三协议直通与 0.1× 缓存计费网关`,
    "",
    `## 实时在售商品清单 (${items.length} 款)`,
    ...(productLines.length > 0 ? productLines : ["- 实时库存加载中，请访问 https://moliply.shop/products 查看最新目录。"]),
    "",
    "## 运营主体与联系 (Legal & Support)",
    `- 运营公司：${BRAND.companyName}`,
    `- 官方网站：${BRAND.storeUrl} | ${BRAND.gatewayUrl}`,
    `- 客服与售后支持：${BRAND.storeUrl}/help#contact`,
    "",
  ].join("\n");

  return new Response(md, {
    status: 200,
    headers: {
      "Content-Type": "text/markdown; charset=utf-8",
      "Cache-Control": "public, max-age=300, stale-while-revalidate=600",
    },
  });
}
