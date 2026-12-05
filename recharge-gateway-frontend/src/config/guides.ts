export type GuideSection = {
  heading: string;
  paragraphs: string[];
  bullets?: string[];
  codeBlock?: string;
};

export type GuideEntry = {
  slug: string;
  title: string;
  seoTitle: string;
  description: string;
  category: string;
  readMinutes: number;
  updatedAt: string;
  answerFirst: string;
  targetHref: string;
  targetLabel: string;
  secondaryHref?: string;
  secondaryLabel?: string;
  sections: GuideSection[];
  faqs: { q: string; a: string }[];
};

export const GUIDES: GuideEntry[] = [
  {
    slug: "chatgpt-plus-zero-password-recharge",
    title: "ChatGPT Plus 免密自助充能全流程：为什么只提交 Session 比代登更安全？",
    seoTitle: "ChatGPT Plus 国内怎么充值？免密 Session 激活码安全原理与流程",
    description:
      "详解 MOLIPLY 免密自助充能机制：无需提供 OpenAI 账号密码，仅提交临时 Session JSON，AES-256-GCM 加密并在 5 分钟内自动销毁，失败自动退卡不扣费。",
    category: "AI 会员充能",
    readMinutes: 3,
    updatedAt: "2026-12-04",
    answerFirst:
      "在 MOLIPLY 购买 ChatGPT Plus / Pro 激活码后，不需要向任何人交出账号密码或邮箱控制权。你只需在本地登录后提取一次临时 Session JSON，系统通过 AES-256-GCM 加密完成官方结算，并在任务结束 5 分钟内自动销毁会话凭证。",
    targetHref: "/products/category/ai-membership",
    targetLabel: "选购 ChatGPT Plus 激活码",
    secondaryHref: "/redeem",
    secondaryLabel: "前往免密充能中心",
    sections: [
      {
        heading: "1. 传统“给账密代充”的三大风险",
        paragraphs: [
          "传统人工代充通常要求提供 OpenAI 邮箱、密码甚至辅助邮箱验证码。这不仅容易触发异地异常登录风控，还会让你的对话记录与隐私暴露在第三方设备中。",
        ],
        bullets: [
          "密码泄露风险：第三方留存登录凭证后可随时再次访问账号。",
          "异地风控锁号：高频人工设备切换极易触发 OpenAI 安全验证或封禁。",
          "重复扣费纠纷：失败后人工核对周期长，缺乏自动化状态追踪。",
        ],
      },
      {
        heading: "2. MOLIPLY 零密码充能的三重安全设计",
        paragraphs: [
          "MOLIPLY 充能中心（/redeem）把「卡密核销」与「账号权限」彻底隔离，全流程自动化执行：",
        ],
        bullets: [
          "临时会话用完即毁：Session JSON 仅用于当次订阅支付，AES-256-GCM 加密存储，任务结束 5 分钟内系统自动彻底清除。",
          "会员状态预检拦截：系统在扣卡前会自动检测目标账号是否已是 Plus/Pro，避免重复充值浪费激活码。",
          "可恢复失败自动退卡：遇到官方网络波动或临时超时，系统自动释放 MOLI-XXXX 激活码，可随时零成本重试。",
        ],
      },
      {
        heading: "3. 三步完成自助充能",
        paragraphs: [
          "全程约 1–3 分钟，页面每 2 秒自动同步一次任务进度（验证账号 → 创建任务 → 提交支付 → 等待确认 → 完成）：",
        ],
        bullets: [
          "第 1 步：在商城选购对应档位，支付后即时获取 MOLI-XXXX-XXXX-XXXX 一次性激活码。",
          "第 2 步：在浏览器登录你的 ChatGPT 账号，访问 chatgpt.com/api/auth/session 复制整页 JSON。",
          "第 3 步：打开 moliply.shop/redeem 粘贴激活码与 Session，等待自动完成即可。",
        ],
      },
    ],
    faqs: [
      {
        q: "提交 Session JSON 会泄漏我的密码吗？",
        a: "不会。Session JSON 不包含你的账号密码，且 MOLIPLY 在任务完成后 5 分钟内自动销毁该临时凭证。",
      },
      {
        q: "充值失败会消耗激活码吗？",
        a: "可恢复的网络或上游超时会自动释放激活码，你可以直接重新提交，不会重复扣卡。",
      },
    ],
  },
  {
    slug: "claude-pro-account-anti-ban-guide",
    title: "Claude Pro 独享成品号选购与防封实战指南（含 30 天质保说明）",
    seoTitle: "Claude Pro 独享成品号安全吗？防封原则与 30 天质保折算规则",
    description:
      "购买 Claude Pro 独享成品号需要注意什么？详解 MOLIPLY 高权重号池交付标准、首次登录环境隔离建议及 30 天按天折算质保政策。",
    category: "独享成品号",
    readMinutes: 4,
    updatedAt: "2026-12-04",
    answerFirst:
      "Claude 对 IP 纯净度与账号环境异常敏感。购买 MOLIPLY 独享成品号后，保持单一固定节点登录、不共享账号、不在质保期内擅自改密或换绑 2FA，即可获得最高稳定性，并享受交付后 30 天内非人为原因掉订阅按天折算/补发保障。",
    targetHref: "/products/category/ai-membership",
    targetLabel: "查看 Claude Pro 成品号",
    secondaryHref: "/help#warranty",
    secondaryLabel: "查看完整质保条款",
    sections: [
      {
        heading: "1. 为什么个人注册 Claude 容易秒封？",
        paragraphs: [
          "Anthropic 风控模型会综合校验注册邮箱信誉、手机号归属运营商（VoIP 虚拟号几乎必拦截）、付款卡 BIN 与首次对话 IP 一致性。普通机房代理加虚拟号注册的账号往往在 24 小时内触发禁用。",
        ],
      },
      {
        heading: "2. 拿到独享成品号后的 4 条铁律",
        paragraphs: [
          "MOLIPLY 交付的成品号均包含独立登录邮箱、密码与辅助邮箱。为保障账号长期稳定及质保有效，请遵循以下使用规范：",
        ],
        bullets: [
          "固定干净住宅/原生节点：避免每次登录在不同国家或万人共享机场 IP 之间频繁跳跃。",
          "严禁多人共享：同一 Claude 账号同时在多个地区 IP 并发登录会立即触发风控。",
          "保留交付凭证：质保期内请勿自行修改主密码、开启或更换 2FA 绑定，以免影响异常核验。",
          "高频 API/代码场景建议走统一网关：如在 Claude Code / Cursor 中高频调用，可配合 moliply.com 统一 API 网关使用，免除账号风控焦虑。",
        ],
      },
      {
        heading: "3. 30 天质保与折算公式",
        paragraphs: [
          "成品号自交付起 30 天内，如非买家原因出现掉订阅或封号，可凭订单号联系在线客服按未使用天数补发或折算退款。公式：剩余价值 = 订单金额 × (30 − 已使用天数) / 30（支付通道已产生手续费不退）。",
        ],
      },
    ],
    faqs: [
      {
        q: "成品号交付包含哪些信息？",
        a: "订单详情会自动展示加密存储的邮箱、登录密码、辅助邮箱与质保到期时间，支持一键复制。",
      },
      {
        q: "如果是跑 Claude Code 写代码，买成品号还是 API 额度更划算？",
        a: "高并发自动化或长上下文项目推荐使用 API 额度（支持 0.1× Prompt Caching 缓存省钱且无单号限流）；日常网页对话推荐购买成品号或代充会员。",
      },
    ],
  },
  {
    slug: "how-to-get-chatgpt-claude-session",
    title: "30 秒提取 ChatGPT Session JSON 与 Claude sessionKey 图文教程",
    seoTitle: "ChatGPT Session JSON 与 Claude sessionKey 怎么获取？最新详细步骤",
    description:
      "手把手教你如何从浏览器获取 ChatGPT /api/auth/session JSON 和 Claude.ai Cookie 中的 sessionKey（sk-ant- 开头），用于免密自助充能。",
    category: "使用教程",
    readMinutes: 2,
    updatedAt: "2026-12-04",
    answerFirst:
      "获取 ChatGPT Session 只需登录后访问 https://chatgpt.com/api/auth/session 并全选复制大括号 {} 包裹的 JSON；获取 Claude sessionKey 只需登录后按 F12 打开开发者工具 → Application → Cookies，复制 sk-ant- 开头的 Cookie 值。",
    targetHref: "/redeem",
    targetLabel: "打开充能中心核销",
    secondaryHref: "/help#session",
    secondaryLabel: "查看帮助中心",
    sections: [
      {
        heading: "一、获取 ChatGPT Session JSON",
        paragraphs: [
          "请在同一浏览器窗口中先正常登录你的 ChatGPT 账号，然后新建标签页打开下方地址：",
        ],
        codeBlock: "https://chatgpt.com/api/auth/session",
        bullets: [
          "页面会显示一段以 { 开头、包含 user 与 accessToken 字段的纯文本 JSON。",
          "使用 Ctrl+A（Mac 为 Cmd+A）全选并复制整段内容。",
          "若页面仅显示 {} 空对象，说明当前浏览器未处于登录状态，请刷新 chatgpt.com 重新登录后再提取。",
        ],
      },
      {
        heading: "二、获取 Claude sessionKey",
        paragraphs: [
          "登录 https://claude.ai 后，在页面任意位置按 F12（或右键 → 检查）打开浏览器开发者工具：",
        ],
        bullets: [
          "切换到顶部标签页 Application（应用）→ 左侧展开 Cookies → 点击 https://claude.ai。",
          "在右侧列表找到 Name 为 sessionKey 的一行。",
          "双击复制其 Value（通常以 sk-ant-sid01-... 开头），粘贴到 MOLIPLY 充能中心即可。",
        ],
      },
    ],
    faqs: [
      {
        q: "提示 Session 已过期怎么处理？",
        a: "在原浏览器退出并重新登录一次对应官网，再重新复制最新提取的 Session 即可。过期凭证会被系统直接拦截，不会消耗你的激活码。",
      },
    ],
  },
  {
    slug: "non-voip-sms-verification-guide",
    title: "为什么 OpenAI / Claude 拒绝虚拟号？美区物理卡（Non-VoIP）零资损接码教程",
    seoTitle: "OpenAI / Claude 手机验证怎么办？美区 Non-VoIP 实体卡自助接码",
    description:
      "Google Voice、TextNow 等 VoIP 虚拟号无法通过 OpenAI、Claude、Google 验证。了解 MOLIPLY 自助接码工作台如何调用美区实体运营商号段实现 120 秒无码自动退款。",
    category: "接码指南",
    readMinutes: 3,
    updatedAt: "2026-12-04",
    answerFirst:
      "OpenAI、Anthropic 与 Google 会拦截 VoIP 虚拟号码段。MOLIPLY 自助接码工作台接入 Hero-SMS、SMSPool 与 5sim 美区实体运营商（Non-VoIP）号池，支持单次核销 120 秒等待窗口：若未收到验证码可免费换号，超时自动撤单并退回激活码，零资损。",
    targetHref: "/products/category/digital",
    targetLabel: "选购接码激活码",
    secondaryHref: "/redeem",
    secondaryLabel: "进入接码工作台",
    sections: [
      {
        heading: "1. VoIP 虚拟号 vs 实体运营商 Non-VoIP 号码",
        paragraphs: [
          "主流 AI 平台在发送 OTP 短信前会查询号码归属运营商（HLR / Carrier Lookup）。低价虚拟号段（VoIP / Landline）通常直接提示“该号码不受支持”或无法收到短信。",
        ],
        bullets: [
          "支持平台：Claude、ChatGPT / OpenAI / Codex、Google、Apple ID、Telegram、Cursor。",
          "推荐地区：优先选择 US（美国物理 Non-VoIP 高通过率）或 GB（英国实体卡号段）。",
        ],
      },
      {
        heading: "2. 零资损状态机保障",
        paragraphs: [
          "传统接码平台常常遇到“收不到码也扣费”的问题。MOLIPLY 在状态机层面做了硬约束：",
        ],
        bullets: [
          "取号仅锁定不消耗：租号后激活码处于 LOCKED_WAITING_OTP 状态，只有成功收到短信验证码才会最终核销为 USED。",
          "45 秒支持免费换号：等待超过 45 秒仍未收到短信，可点击「换号」自动向上游退号退款并分配新号码。",
          "120 秒超时自动释放：超过接收窗口未收到验证码，系统自动向接码上游撤单退款，并将 MOLI 激活码退回可用状态。",
        ],
      },
    ],
    faqs: [
      {
        q: "接码一直收不到短信怎么办？",
        a: "请确保你的代理 IP 地区与所选号码国家尽量一致（例如选美国号码配合美国干净 IP），并在等待满 45 秒后点击免费换号。",
      },
    ],
  },
  {
    slug: "claude-code-vs-cursor-cost-guide",
    title: "AI 编程方案对比：开 Pro 订阅会员 vs 按量 API 网关怎么选更省钱？",
    seoTitle: "Claude Code 与 Cursor 怎么选？包月会员 vs 0.1× 缓存 API 网关成本对比",
    description:
      "对比 ChatGPT Plus / Claude Pro 固定月费订阅与 MOLIPLY.COM 统一多模型 API 网关（支持 0.1× Prompt Caching）的真实适用场景与成本差异。",
    category: "方案对比",
    readMinutes: 3,
    updatedAt: "2026-12-04",
    answerFirst:
      "如果以日常网页端对话、联网检索、画图和轻量代码辅助为主，选择商城的 ChatGPT Plus / Claude Pro 月付订阅性价比最高；如果是重度运行 Claude Code、Cline、Roo Code 等多轮 Agent 工作流，接入 moliply.com 按量 API 网关并启用 0.1× Prompt Caching，既不会触发单号 5 小时限流，输入成本还可节省高达 90%。",
    targetHref: "/products",
    targetLabel: "浏览商城订阅商品",
    secondaryHref: "https://moliply.com/integrations/claude-code",
    secondaryLabel: "查看 Claude Code 网关配置",
    sections: [
      {
        heading: "1. 两种消费模式的真实边界",
        paragraphs: [
          "订阅会员与 API 按量计费并非相互替代，而是服务于截然不同的工作负载：",
        ],
        bullets: [
          "网页端高频轻中度使用 → 选商城订阅 / 独享成品号：固定月费封顶，无需关心单次上下文 Token 波动。",
          "IDE / CLI Agent 自动化编码 → 选 API 网关按量计费：无需担心官方网页端 5 小时对话次数上限，且余额永不过期。",
        ],
      },
      {
        heading: "2. 商城与网关的无缝互通",
        paragraphs: [
          "在 MOLIPLY 商城（moliply.shop）下单 API 算力额度包时，系统支持使用下单邮箱一键直充或免密 SSO 登录至 MOLIPLY.COM 控制台，直接管理 sk-moliply 密钥与实时用量账单。",
        ],
      },
    ],
    faqs: [
      {
        q: "API 算力额度有有效期吗？",
        a: "没有。通过 MOLIPLY 购买的统一 API 算力额度永不过期，可在 Claude、GPT、Gemini、DeepSeek 与 Grok 之间通用。",
      },
    ],
  },
];

export function getGuideBySlug(slug: string): GuideEntry | undefined {
  return GUIDES.find((g) => g.slug === slug);
}
