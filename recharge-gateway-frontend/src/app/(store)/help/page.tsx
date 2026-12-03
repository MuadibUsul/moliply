import type { Metadata } from "next";
import { HelpCenterClient, type HelpPolicy, type HelpTopic } from "@/components/HelpCenterClient";
import { BRAND } from "@/config/brand";

export const metadata: Metadata = {
  title: "帮助中心 · 核销指南、服务条款与售后政策",
  description:
    "MOLIPLY 帮助中心：查看订单与卡密获取、MOLI 激活码免密核销、ChatGPT / Claude Session 提取指引、服务条款、隐私政策及 30 天质保说明。",
  alternates: {
    canonical: `${BRAND.storeUrl}/help`,
  },
  openGraph: {
    title: `帮助中心 — ${BRAND.nameEn}`,
    description: "订单交付、MOLI 免密核销、Session 提取教程与质保售后规则。",
    url: `${BRAND.storeUrl}/help`,
    siteName: BRAND.nameEn,
    type: "website",
    locale: "zh_CN",
    images: [{ url: "/opengraph-image", width: 1200, height: 630, alt: "MOLIPLY 帮助中心" }],
  },
};

const TOPICS: HelpTopic[] = [
  {
    id: "orders",
    number: "01",
    title: "查看订单与获取卡密",
    desc: "登录订单中心查看支付状态与交付信息。",
    icon: "receipt",
    paragraphs: [
      "支付完成后，系统会自动跳转到交付结果页，同时把 MOLI 激活码或成品号账密写入你的订单。",
      "下单时填写的邮箱和密码就是订单账户。之后打开「我的订单」登录，即可查看完整交付内容。首次下单会自动创建账户。",
    ],
    faqs: [
      { q: "订单交付内容在哪里？", a: "使用下单邮箱和密码登录「我的订单」，在对应订单详情中查看激活码或账密。" },
      { q: "忘记订单密码怎么办？", a: "联系在线客服并提供订单编号，核实后可为你的账户重置密码；旧登录凭证会立即失效。" },
      { q: "订单显示已支付但没有卡密？", a: "可能是库存补充中。订单页会显示「备货中」，客服会尽快处理；也可联系在线客服优先跟进。" },
    ],
  },
  {
    id: "redeem",
    number: "02",
    title: "MOLI 激活码核销",
    desc: "验证激活码并进入自助充能流程。",
    icon: "key",
    paragraphs: [
      "MOLI 激活码是商城发放的一次性核销凭证，格式为 MOLI-XXXX-XXXX-XXXX，仅可绑定一个目标账号。",
      "打开免密自助充能中心，输入激活码并验证；通过后按页面提示提交 Session，系统会自动创建任务并完成充值。",
    ],
    faqs: [
      { q: "激活码可以给别人用吗？", a: "激活码尚未绑定账号前可以转让，但一旦首次提交并绑定账号，便无法为其他账号使用。" },
      { q: "提示激活码已核销怎么办？", a: "说明该卡密已完成充值任务。请到「我的订单」查看交付记录；如有疑问，凭订单号联系客服核实。" },
    ],
  },
  {
    id: "session",
    number: "03",
    title: "Session JSON 使用指引",
    desc: "查看 ChatGPT / Claude 账户会话信息提交步骤。",
    icon: "json",
    paragraphs: [
      "ChatGPT：登录目标账号后访问 https://chatgpt.com/api/auth/session，复制整页 JSON（以 { 开头），粘贴到充能中心即可。",
      "Claude：登录 claude.ai 后打开开发者工具，在 Application / Cookies 中找到 sessionKey，复制其值（以 sk-ant- 开头）并粘贴提交。",
      "Session 仅用于本次订阅升级，系统会加密保存并在任务结束后 5 分钟内清除。请勿向任何人提供账号密码。",
    ],
    faqs: [
      { q: "Session 过期了怎么办？", a: "重新登录对应网站并重新复制最新的 Session 即可。过期的凭证会被系统直接拦截，不会消耗激活码。" },
      { q: "提示账号已是会员？", a: "系统预检发现账号已处于 Plus/Pro 状态时会阻止重复充值，激活码不会被消耗。" },
    ],
  },
  {
    id: "recharge",
    number: "04",
    title: "常见充值问题",
    desc: "处理失败、超时与状态异常。",
    icon: "alert",
    paragraphs: [
      "充值任务会经历「验证账号 → 创建任务 → 提交支付 → 等待确认 → 完成」五个阶段，页面每 2 秒自动刷新一次状态。",
      "因上游网络波动、临时超时等可恢复原因导致的失败，系统会自动释放激活码，可以直接在充能中心重试，不会重复扣卡。",
    ],
    faqs: [
      { q: "充值失败会扣卡密吗？", a: "可恢复失败会自动释放激活码，可安全重试。若任务进入人工复核状态，请联系客服并提供任务编号。" },
      { q: "充值后会员没有立即生效？", a: "通常在 1–2 分钟内生效。请刷新 ChatGPT / Claude 页面；如仍未生效，保留任务编号联系客服。" },
    ],
  },
  {
    id: "delivery",
    number: "05",
    title: "自动发货说明",
    desc: "了解成品号与激活码的交付方式。",
    icon: "package",
    paragraphs: [
      "激活码类商品：支付后自动发放 MOLI 激活码，需前往免密自助充能中心完成核销。",
      "成品号类商品：支付后自动发放完整账密（邮箱、密码、辅助邮箱与质保日期），可在订单详情复制全部内容。",
      "所有交付内容均展示在订单详情中，并以加密形式存储，仅用于订单账户与售后核验。",
    ],
    faqs: [
      { q: "成品号首次登录要注意什么？", a: "请妥善保存交付账密与辅助邮箱信息，不要共享账号或频繁切换地区；质保期内请勿擅自修改密码或 2FA，以免影响售后。" },
      { q: "可以改邮箱吗？", a: "成品号不支持更换主邮箱，请保留交付邮箱信息用于后续登录与售后。" },
    ],
  },
  {
    id: "warranty-guide",
    number: "06",
    title: "质保与售后说明",
    desc: "了解质保范围、处理流程与折算规则。",
    icon: "shield",
    paragraphs: [
      "成品号类商品：自交付起 30 天内，如出现非买家原因的掉订阅或封号，可按未使用天数补发同档账号或折算退款。",
      "代充激活码类商品：保障充值到账；如因上游卡源异常导致掉订阅，按剩余天数折算处理。",
    ],
    faqs: [
      { q: "修改密码或 2FA 会影响质保吗？", a: "如因自行修改密码、2FA、换绑邮箱/辅助邮箱或共享账号导致无法登录、掉订阅或封号，不在质保范围。需要修改安全设置时请先联系客服确认。" },
      { q: "官方模型暂时不可用算售后吗？", a: "官方服务器容量波动、模型暂时不可用、地区限制或手机验证等非本站交付问题，不属于售后范围；可参考客服指引稍后重试。" },
      { q: "退款金额如何计算？", a: "按未使用天数折算，例如 30 天质保、使用 8 天，剩余价值 = 订单金额 × (30-8)/30；支付通道已产生的费用不退。" },
    ],
  },
];

const POLICIES: HelpPolicy[] = [
  {
    id: "terms",
    title: "服务条款",
    paragraphs: [
      "MOLIPLY 由 Mosiken LLC 独立运营，提供正版软件订阅代付与数字商品自动交付服务。下单即表示你已阅读并同意本条款及对应商品的说明。",
      "用户应确保在合法合规的网络环境下使用所购买的数字服务，并遵守对应服务商的使用条款。因用户自身违规使用导致的账号限制、封禁或权益损失，由用户自行承担。",
      "商品价格、权益与交付时效以商品页展示为准。数字商品具有可复制性，除质量问题外，交付后不支持无理由退款。",
    ],
  },
  {
    id: "privacy",
    title: "隐私政策",
    paragraphs: [
      "Mosiken LLC（旗下品牌 MOLIPLY）仅收集完成订单交付所必需的信息：接收邮箱、订单记录、交付凭证与必要的客户端 IP 地址。订单密码使用加盐哈希存储，我们不会保存或向第三方披露明文密码。",
      "用户提交的 Session / Session Key 仅用于完成本次订阅升级，使用 AES-256-GCM 加密存储，并在任务结束后 5 分钟内清除。",
      "我们不会向第三方出售用户信息；除支付通道、上游服务商与法律法规要求外，不会对外披露订单信息。",
    ],
  },
  {
    id: "warranty",
    title: "售后与质保",
    paragraphs: [
      "本政策适用于 MOLIPLY 商城销售的数字权益。质保期、售后范围以对应商品页和订单记录为准；商品页标注优先于本页通用说明。",
      "成品号类：交付后 30 天内，非买家原因出现掉订阅或封号，可按未使用天数补发或折算退款；代充类：保障充值到账，因卡源问题掉订阅按剩余天数处理，封号不保。",
      "不在售后范围：自行修改密码/2FA/换绑邮箱、共享账号、频繁切换地区或网络；官方服务器容量波动、模型暂不可用、地区限制、手机验证等非本站交付问题；违反服务商条款或法律法规导致的限制。",
      "申请售后请提供订单编号、问题描述与截图，通过页面在线客服提交。折算示例：30 天质保、使用 8 天，剩余价值 = 订单金额 × (30-8)/30；支付通道已产生的费用不退。",
    ],
  },
];

const FAQ_JSON_LD = {
  "@context": "https://schema.org",
  "@type": "FAQPage",
  mainEntity: TOPICS.flatMap((topic) =>
    topic.faqs.map((faq) => ({
      "@type": "Question",
      name: faq.q,
      acceptedAnswer: {
        "@type": "Answer",
        text: faq.a,
      },
    })),
  ),
};

export default function HelpPage() {
  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(FAQ_JSON_LD) }}
      />
      <HelpCenterClient topics={TOPICS} policies={POLICIES} />
    </>
  );
}
