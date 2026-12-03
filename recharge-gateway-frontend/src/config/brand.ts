export const BRAND = {
  nameEn: "MOLIPLY",
  nameCn: "Digital Supply",
  companyName: "Mosiken LLC",
  companyUpper: "MOSIKEN LLC",
  subtitle: "AI 会员 · 软件订阅 · 数字商品",
  slogan: "让优质数字服务，触手可及。",
  codePrefix: "MOLI",
  description:
    "MOLIPLY 提供 AI 会员、软件订阅、API 额度与数字商品的 24 小时自动交付服务。下单、支付、核销进度全程可查。",
  palette: {
    bg: "#E6F4F9",
    primary: "#072D47",
    accent: "#0284C7",
  },
  gatewayUrl: "https://moliply.com",
  apiBaseUrl: "https://api.moliply.com",
  contactWechat: process.env.NEXT_PUBLIC_CONTACT_WECHAT || "MOLIPLY-SUPPORT",
  storeUrl: process.env.NEXT_PUBLIC_STORE_URL || "https://moliply.shop",
  redeemUrl: process.env.NEXT_PUBLIC_REDEEM_URL || "https://moliply.shop/redeem",
} as const;

export const NAV_LINKS = [
  { href: "/", label: "首页" },
  { href: "/products", label: "全部商品" },
  { href: "/products/category/ai-membership", label: "AI 会员" },
  { href: "/redeem", label: "自助充能" },
  { href: "/help", label: "帮助中心" },
] as const;

export const FOOTER_LINKS = [
  { href: "/help#terms", label: "服务条款" },
  { href: "/help#privacy", label: "隐私政策" },
  { href: "/orders", label: "我的订单" },
  { href: "/help#contact", label: "联系客服" },
] as const;

export const ASSURANCES = [
  { icon: "bolt", title: "24H 自动发货", desc: "支付完成后系统即时交付" },
  { icon: "shield", title: "安全便捷", desc: "免密核销，凭证加密保存" },
  { icon: "pulse", title: "交付进度可查", desc: "订单与充能状态实时更新" },
  { icon: "headset", title: "专业售后", desc: "质保期内按规则处理" },
] as const;

export const CATEGORY_CARDS = [
  {
    key: "AI_MEMBERSHIP",
    title: "AI 会员",
    subtitle: "ChatGPT · Claude · Gemini",
    href: "/products/category/ai-membership",
    icon: "sparkles",
    tone: "mint",
  },
  {
    key: "SOFTWARE",
    title: "软件订阅",
    subtitle: "Cursor · Notion · Adobe",
    href: "/products/category/software",
    icon: "layers",
    tone: "olive",
  },
  {
    key: "DIGITAL",
    title: "数字商品",
    subtitle: "API 额度 · 激活码 · 数字权益",
    href: "/products/category/digital",
    icon: "gem",
    tone: "lilac",
  },
  {
    key: "REDEEM",
    title: "自助充能中心",
    subtitle: "MOLI 激活码 · 自动核销",
    href: "/redeem",
    icon: "zap",
    tone: "flame",
  },
] as const;

export const DELIVERY_LABELS: Record<string, string> = {
  ACTIVATION_CODE: "MOLI 激活码",
  ACCOUNT_CREDENTIALS: "账密直发",
};

export const CATEGORY_LABELS: Record<string, string> = {
  AI_MEMBERSHIP: "AI 会员",
  SOFTWARE: "软件订阅",
  DEVELOPER: "开发工具",
  DESIGN: "设计创作",
  DIGITAL: "数字商品",
  API: "API 额度",
};

export const ADMIN_TOKEN_KEY = "moliply_admin_token";
export const USER_TOKEN_KEY = "moliply_user_token";
export const USER_EMAIL_KEY = "moliply_user_email";
export const CART_KEY = "moliply_cart_v1";
export const LAST_TASK_KEY = "moliply_last_redeem_task";
