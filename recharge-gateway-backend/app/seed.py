"""Demo catalogue, activation-code stock and account inventory.

The seed only runs when the products table is empty. All credentials and card
codes below are fictitious development fixtures, never real accounts.
"""

from __future__ import annotations

import logging
from decimal import Decimal

from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    AccountInventory,
    ActivationCode,
    ChannelMode,
    CodeStatus,
    Coupon,
    DeliveryType,
    FreeAccountPool,
    FreeAccountStatus,
    FulfillmentStrategy,
    InventoryStatus,
    Product,
    ProductCategory,
    ProductVariant,
    SkuType,
)
from app.services.code_generator import generate_code
from app.services.crypto import encrypt_text, mask_email

logger = logging.getLogger(__name__)

FEATURES = [
    {"title": "自动发货", "desc": "付款完成后系统自动交付，无需等待人工。", "icon": "bolt"},
    {"title": "核销进度", "desc": "任务状态实时更新，充能进度随时可查。", "icon": "pulse"},
    {"title": "卡密验证", "desc": "一次性 MOLI 激活码，绑定账号后不可转移。", "icon": "shield"},
    {"title": "售后服务", "desc": "交付异常可提交售后，专业客服协助处理。", "icon": "headset"},
]


def _product(
    *,
    slug: str,
    name: str,
    subtitle: str,
    category: ProductCategory,
    brand: str,
    logo_key: str,
    delivery_type: DeliveryType,
    price: str,
    original_price: str,
    sold_count: int,
    badge: str | None,
    tags: list[str],
    warranty: str,
    delivery_note: str,
    description: str,
    usage_steps: list[str],
    faq: list[dict],
    variants: list[dict],
    sort_order: int,
    base_sales_count: int = 0,
) -> Product:
    product = Product(
        slug=slug,
        name=name,
        subtitle=subtitle,
        category=category,
        brand=brand,
        logo_key=logo_key,
        delivery_type=delivery_type,
        price=Decimal(price),
        original_price=Decimal(original_price),
        sold_count=sold_count,
        base_sales_count=base_sales_count,
        badge=badge,
        tags=tags,
        warranty=warranty,
        delivery_note=delivery_note,
        description=description,
        usage_steps=usage_steps,
        features=FEATURES,
        faq=faq,
        active=True,
        sort_order=sort_order,
    )
    for index, variant in enumerate(variants):
        product.variants.append(
            ProductVariant(
                label=variant["label"],
                months=variant.get("months", 1),
                price=Decimal(variant["price"]),
                original_price=Decimal(variant.get("original_price", variant["price"])),
                sku_type=SkuType(variant["sku_type"]) if variant.get("sku_type") else None,
                channel_mode=ChannelMode(variant.get("channel_mode", "UPSTREAM")),
                sort_order=index,
            )
        )
    return product


def build_icebreaker() -> Product:
    """Low-threshold trial card: cheapest possible first order."""
    return _product(
        slug="ai-icebreaker-trial",
        name="[新人破冰] AI 极速充能体验卡",
        subtitle="临时会话权益 · 3 分钟上手 · MOLI 激活码",
        category=ProductCategory.DIGITAL,
        brand="MOLIPLY",
        logo_key="default",
        delivery_type=DeliveryType.ACTIVATION_CODE,
        price="3.90",
        original_price="19.90",
        sold_count=0,
        base_sales_count=320,
        badge="新人首选",
        tags=["低门槛体验", "自动发码", "核销即生效"],
        warranty="核销到账保障 · 单次权益",
        delivery_note="付款后立即发放 MOLI 激活码，核销即生效",
        description=(
            "一杯奶茶钱以内，先体验一次完整的 MOLIPLY 充能流程。"
            "付款后系统自动发放 MOLI 激活码，到免密自助充能中心核销即可，全程无需提交密码。\n\n"
            "体验卡提供临时会话权益，适合先小额试单、确认交付链路顺畅，再升级到 Plus / Pro 正式套餐。"
        ),
        usage_steps=[
            "下单并完成支付",
            "在订单交付页复制 MOLI 激活码",
            "打开免密自助充能中心核销",
            "按页面提示确认权益到账",
        ],
        faq=[
            {"q": "体验卡和正式套餐有什么区别？", "a": "体验卡是单次临时会话权益，价格低、核销最简；正式套餐是完整一个月的会员订阅。"},
            {"q": "体验卡需要提交 Session 吗？", "a": "不需要，核销即生效，直接进入权益发放。"},
            {"q": "可以先买体验卡再补差价升级吗？", "a": "体验卡为独立权益，升级时正常购买正式套餐即可，两者不冲突。"},
        ],
        variants=[
            {"label": "单次体验", "months": 1, "price": "3.90", "original_price": "19.90", "sku_type": "GENERIC_DIGITAL"}
        ],
        sort_order=0,
    )


def build_jit_account() -> Product:
    """Finished account upgraded only after payment, so it never ages in stock."""
    return _product(
        slug="chatgpt-plus-jit-account",
        name="ChatGPT Plus 满月成品号",
        subtitle="下单即充 · 交付起算满 30 天",
        category=ProductCategory.AI_MEMBERSHIP,
        brand="ChatGPT",
        logo_key="gpt",
        delivery_type=DeliveryType.ACCOUNT_CREDENTIALS,
        price="198.00",
        original_price="228.00",
        sold_count=0,
        base_sales_count=86,
        badge="足月交付",
        tags=["下单即充", "满 30 天", "独享账号"],
        warranty="自交付起 30 天质保 · 掉会员按天折算赔付",
        delivery_note="付款后实时升级并交付账密，订阅从交付时刻起算满 30 天",
        description=(
            "成品号现充现发：付款后系统锁定一个干净的免费账号并即时升级为 Plus，"
            "确认订阅生效后才把账号密码交付给你，订阅期从交付时刻开始计算满 30 天。\n\n"
            "因为备货的是零月租的免费号，不会出现“库存放了两周才卖出”的掉期损耗，"
            "到手的订阅天数始终是完整的 30 天。"
        ),
        usage_steps=[
            "下单并完成支付",
            "等待 1–3 分钟自动升级完成",
            "在订单详情复制账号与辅助邮箱信息",
            "首次登录后立即修改密码并保留辅助邮箱",
        ],
        faq=[
            {"q": "为什么叫下单即充？", "a": "账号在付款后才升级，订阅期从交付时刻开始，不会白跑库存时间。"},
            {"q": "需要等多久？", "a": "通常 1–3 分钟；高峰期顺延，失败会自动转人工处理。"},
            {"q": "质保如何计算？", "a": "自交付起 30 天内非买家原因掉会员，按剩余天数折算赔付或补发。"},
        ],
        variants=[{"label": "1个月（下单即充）", "months": 1, "price": "198.00", "original_price": "228.00"}],
        sort_order=4,
    )

def build_sms_ai() -> Product:
    """Receipt for Claude/ChatGPT signups: the volume SKU of this category."""
    return _product(
        slug="sms-ai-verify",
        name="[秒发] Claude / ChatGPT 海外实体卡自助接码",
        subtitle="100% Non-VoIP 实体卡号段 · 收不到码不扣次数",
        category=ProductCategory.DIGITAL,
        brand="MOLIPLY",
        logo_key="default",
        delivery_type=DeliveryType.ACTIVATION_CODE,
        price="8.80",
        original_price="15.00",
        sold_count=0,
        base_sales_count=286,
        badge="秒发",
        tags=["Non-VoIP", "实体卡号段", "换号不扣次"],
        warranty="收不到码免费换号 · 收到码才核销",
        delivery_note="付款后立即发放接码激活码，取号即显示完整海外号码",
        description=(
            "为 Claude / ChatGPT 注册准备一个干净的海外实体卡号码，取号后号码直接显示，短信到达后自动高亮验证码。\n\n"
            "120 秒内没收到短信可以免费换号，上游同步取消退款，激活码不扣次数；只有真正收到验证码才核销。"
        ),
        usage_steps=[
            "下单并完成支付",
            "在订单页面复制接码激活码",
            "打开接码工作台，验证激活码并选择平台与地区",
            "把分配的号码填入目标平台",
            "收到短信后复制高亮验证码",
        ],
        faq=[
            {"q": "什么是 Non-VoIP？", "a": "号码来自真实移动运营商的实体卡号段，不是网络电话，注册通过率明显更高。"},
            {"q": "收不到码会扣次数吗？", "a": "不会。120 秒未收到可免费换号，激活码回到可用状态。"},
            {"q": "同一个号码能收多次码吗？", "a": "一次取号对应一条验证短信；收到码后本次即完成核销。"},
        ],
        variants=[
            {"label": "单次接码", "months": 1, "price": "8.80", "original_price": "15.00", "sku_type": "SMS_VERIFY"}
        ],
        sort_order=0,
    )


def build_sms_universal() -> Product:
    """Same engine, priced for one-off Google/Apple/Telegram verification."""
    return _product(
        slug="sms-universal-verify",
        name="[通用] Google / Apple ID / TG 海外纯净接码",
        subtitle="24H 全自动取号收码 · 通用平台",
        category=ProductCategory.DIGITAL,
        brand="MOLIPLY",
        logo_key="default",
        delivery_type=DeliveryType.ACTIVATION_CODE,
        price="4.90",
        original_price="9.90",
        sold_count=0,
        base_sales_count=342,
        badge="通用",
        tags=["全自动", "24H", "多平台"],
        warranty="收不到码免费换号 · 收到码才核销",
        delivery_note="付款后立即发放接码激活码，工作台内自助取号",
        description=(
            "Google、Apple ID、Telegram 等平台的验证短信代收，24 小时全自动，无需人工排队。\n\n"
            "同样支持 120 秒内免费换号，收不到码不扣次数，适合批量注册与低频验证。"
        ),
        usage_steps=[
            "下单并完成支付",
            "复制接码激活码",
            "在工作台选择平台与地区并取号",
            "把号码填入目标平台",
            "收到短信后复制验证码",
        ],
        faq=[
            {"q": "支持哪些平台？", "a": "Google、Apple ID、Telegram 等常见平台；Claude / ChatGPT 建议购买专用档位成功率更高。"},
            {"q": "收不到码怎么办？", "a": "45 秒后可点免费换号，不扣激活码次数。"},
        ],
        variants=[
            {"label": "单次接码", "months": 1, "price": "4.90", "original_price": "9.90", "sku_type": "SMS_VERIFY"}
        ],
        sort_order=0,
    )


def seed_demo_data(db: Session) -> None:
    if db.query(Product.id).first():
        return

    logger.info("Seeding MOLIPLY demo catalogue")
    chatgpt_recharge_faq = [
        {
            "q": "MOLI 激活码如何使用？",
            "a": "付款后在订单详情复制 MOLI 激活码，前往免密自助充能中心，按页面指引粘贴 ChatGPT Session JSON 即可。",
        },
        {
            "q": "充值期间会泄露我的密码吗？",
            "a": "无需提供账号密码。Session 仅用于完成本次订阅升级，任务结束后系统会在 5 分钟内清除登录凭证。",
        },
        {
            "q": "为什么提示账号已是会员？",
            "a": "系统预检发现账号已处于 Plus/Pro 状态时会拦截充值，激活码不会被消耗，可直接用于其他账号。",
        },
        {
            "q": "充值失败会扣卡密吗？",
            "a": "因上游网络波动等可恢复原因失败时，激活码会自动释放，可在充能中心重试。",
        },
    ]

    chatgpt_recharge = _product(
        slug="chatgpt-plus-1m-recharge",
        name="ChatGPT Plus",
        subtitle="1个月代充 · MOLI 激活码",
        category=ProductCategory.AI_MEMBERSHIP,
        brand="ChatGPT",
        logo_key="gpt",
        delivery_type=DeliveryType.ACTIVATION_CODE,
        price="133.00",
        original_price="199.00",
        sold_count=2368,
        base_sales_count=312,
        badge="热销",
        tags=["免密代充", "自动核销", "24小时自动发货"],
        warranty="充值到账保障 · 不包个人违规封号",
        delivery_note="付款后自动发放 MOLI 激活码与充能中心链接",
        description=(
            "通过 MOLIPLY 商城购买后，系统自动发放 MOLI 激活码。"
            "无需提供 ChatGPT 账号密码，只需在免密自助充能中心提交浏览器 Session，即可由充能引擎完成 Plus 订阅升级。\n\n"
            "充能任务全程状态可追踪，账号凭证加密保存并在任务结束后自动清除。"
        ),
        usage_steps=[
            "在本页选择服务规格并完成支付",
            "在订单交付页复制 MOLI 激活码",
            "打开免密自助充能中心，验证激活码",
            "登录 ChatGPT 后复制 Session JSON 并提交",
            "等待自动充能完成，刷新 ChatGPT 页面确认权益",
        ],
        faq=chatgpt_recharge_faq,
        variants=[
            {"label": "1个月", "months": 1, "price": "133.00", "original_price": "199.00", "sku_type": "CHATGPT_PLUS_1M"},
            {"label": "3个月", "months": 3, "price": "399.00", "original_price": "597.00", "sku_type": "CHATGPT_PLUS_3M"},
            {"label": "12个月", "months": 12, "price": "1588.00", "original_price": "2388.00", "sku_type": "CHATGPT_PLUS_12M"},
        ],
        sort_order=1,
    )
    claude_account = _product(
        slug="claude-pro-account",
        name="Claude Pro",
        subtitle="1个月独享成品号 · 专属住宅 IP 一键整合包 · 满 30 天",
        category=ProductCategory.AI_MEMBERSHIP,
        brand="Claude",
        logo_key="claude",
        delivery_type=DeliveryType.ACCOUNT_CREDENTIALS,
        price="188.00",
        original_price="218.00",
        sold_count=1268,
        base_sales_count=268,
        badge="推荐",
        tags=["独享账号", "一键整合包", "满 30 天质保"],
        warranty="自交付起满 30 天质保 · 专属美国住宅 IP 隧道防封",
        delivery_note="付款后自动签发专属交付密钥，并支持在订单页一键下载 Windows / macOS / Linux 免配置整合包",
        description=(
            "Claude Pro 高权重美区独享成品号，经 3 天原生美国住宅 ISP 环境自然养号沉淀后按单开通，自交付起算满 30 天有效期。\n\n"
            "付款后订单页直接提供一键客户端整合包（Windows / macOS / Linux），内置该账号绑定的专属静态住宅出口隧道与登录凭证，解压双击即用，无需梯子与复杂配置。"
        ),
        usage_steps=[
            "下单并完成支付（如遇按单实时激活 Pro，约 1–3 分钟自动完成）",
            "在订单交付页点击「一键下载整合包」（支持 Windows / macOS / Linux）",
            "解压压缩包后双击启动器即可直连专属住宅 IP 使用 Claude Pro",
            "如遇问题保留订单号联系在线客服",
        ],
        faq=[
            {"q": "什么是专属住宅 IP 一键整合包？", "a": "每个账号终身绑定一个独立的美国静态住宅 IP，整合包内置了免配置加密隧道与登录凭证，双击即可从该固定 IP 登录使用，大幅降低异地登录封号风险。"},
            {"q": "订阅有效期是满 30 天吗？", "a": "是的。号池采用成熟白号按单实时激活 Pro 或微热备机制，确保交付到手的订阅周期足月。"},
            {"q": "质保如何计算？", "a": "自交付日起 30 天内如因账号本身异常，按剩余天数折算赔付或免费换新。"},
        ],
        variants=[{"label": "1个月（独享整合包）", "months": 1, "price": "188.00", "original_price": "218.00"}],
        sort_order=2,
    )
    claude_account.fulfillment_strategy = FulfillmentStrategy.CCE_ACCOUNT_KEY
    chatgpt_account = _product(
        slug="chatgpt-plus-account",
        name="ChatGPT Plus",
        subtitle="独享成品号 · 满月质保",
        category=ProductCategory.AI_MEMBERSHIP,
        brand="ChatGPT",
        logo_key="gpt",
        delivery_type=DeliveryType.ACCOUNT_CREDENTIALS,
        price="188.00",
        original_price="218.00",
        sold_count=986,
        base_sales_count=214,
        badge="新品",
        tags=["独享账号", "满月质保", "自动发货"],
        warranty="30 天质保 · 掉会员按天折算赔付",
        delivery_note="付款后自动发送邮箱、密码与辅助邮箱",
        description=(
            "已开通 ChatGPT Plus 的独立账号，交付完整邮箱与密码，无需自己注册或准备海外邮箱。"
            "适合不想处理充值流程、希望即买即用的用户。\n\n"
            "账号采用美国账单与独立卡源生产，交付后请勿频繁切换地区或共享登录。"
        ),
        usage_steps=[
            "下单并完成支付",
            "订单详情复制完整账密",
            "登录 chatgpt.com 并确认 Plus 标识",
            "建议修改密码并妥善保管辅助邮箱",
        ],
        faq=[
            {"q": "登录需要邮箱验证码吗？", "a": "首次登录通常可直接使用交付的密码，如触发验证请使用交付的辅助邮箱或联系售后。"},
            {"q": "可以换绑自己的邮箱吗？", "a": "成品号不支持换绑主邮箱，请保留交付邮箱信息。"},
            {"q": "掉会员怎么办？", "a": "30 天质保期内按剩余天数折算赔付，具体以售后工单为准。"},
        ],
        variants=[{"label": "1个月", "months": 1, "price": "188.00", "original_price": "218.00"}],
        sort_order=3,
    )
    claude_recharge = _product(
        slug="claude-pro-1m-recharge",
        name="Claude Pro",
        subtitle="1个月免密代充 · MOLI 激活码",
        category=ProductCategory.AI_MEMBERSHIP,
        brand="Claude",
        logo_key="claude",
        delivery_type=DeliveryType.ACTIVATION_CODE,
        price="166.00",
        original_price="198.00",
        sold_count=864,
        base_sales_count=176,
        badge="热门",
        tags=["免密代充", "自动核销", "24小时自动发货"],
        warranty="充值到账保障",
        delivery_note="付款后自动发放 MOLI 激活码",
        description=(
            "为你的 Claude 账号升级 Pro 会员，无需提供登录密码。"
            "购买后获得 MOLI 激活码，在免密自助充能中心提交 Claude Session Key 即可。\n\n"
            "充值过程由上游通道完成，订单状态与充能进度全程可查。"
        ),
        usage_steps=[
            "下单并完成支付",
            "在订单交付页复制 MOLI 激活码",
            "前往免密自助充能中心验证激活码",
            "按指引粘贴 Claude Session Key 并提交",
            "等待上游通道完成充值",
        ],
        faq=[
            {"q": "Claude Session Key 在哪里获取？", "a": "登录 claude.ai 后打开开发者工具，在 Application/Cookies 中复制 sessionKey 的值。"},
            {"q": "需要提供密码吗？", "a": "不需要。仅提交临时 Session Key，任务结束后系统会清除凭证。"},
            {"q": "充值失败怎么办？", "a": "可恢复失败会自动释放激活码，重试即可；如持续失败请联系在线客服。"},
        ],
        variants=[
            {"label": "1个月", "months": 1, "price": "166.00", "original_price": "198.00", "sku_type": "CLAUDE_PRO_1M"}
        ],
        sort_order=4,
    )
    warranty_recharge = _product(
        slug="chatgpt-plus-warranty",
        name="ChatGPT Plus",
        subtitle="30天无忧质保版 · 正规卡源",
        category=ProductCategory.AI_MEMBERSHIP,
        brand="ChatGPT",
        logo_key="gpt",
        delivery_type=DeliveryType.ACTIVATION_CODE,
        price="153.00",
        original_price="218.00",
        sold_count=532,
        base_sales_count=138,
        badge="质保",
        tags=["30天质保", "正规卡源", "免密代充"],
        warranty="30 天卡源质保 · 掉会员全额重充或按天退款",
        delivery_note="付款后自动发放 MOLI 激活码与质保说明",
        description=(
            "使用更稳定的正规卡源，并提供 30 天卡源质保。"
            "若 30 天内因卡源问题导致会员掉线，可申请全额重充或按剩余天数退款。\n\n"
            "适合追求长期稳定、不希望反复售后的用户。"
        ),
        usage_steps=[
            "选择 30 天无忧质保版并完成下单",
            "复制订单中的 MOLI 激活码",
            "在充能中心提交 ChatGPT Session",
            "充值成功后保留订单号以享受质保",
        ],
        faq=chatgpt_recharge_faq
        + [
            {"q": "质保版和普通版有什么区别？", "a": "质保版使用更稳定的卡源，并额外提供 30 天卡源掉线保障。"},
            {"q": "如何申请质保？", "a": "凭订单号联系在线客服，核实掉会员原因后按政策重充或退款。"},
        ],
        variants=[
            {"label": "1个月", "months": 1, "price": "153.00", "original_price": "218.00", "sku_type": "CHATGPT_PLUS_1M"}
        ],
        sort_order=5,
    )
    cursor = _product(
        slug="cursor-pro",
        name="Cursor Pro",
        subtitle="1个月软件订阅 · 独立账号",
        category=ProductCategory.SOFTWARE,
        brand="Cursor",
        logo_key="cursor",
        delivery_type=DeliveryType.ACCOUNT_CREDENTIALS,
        price="118.00",
        original_price="148.00",
        sold_count=432,
        base_sales_count=148,
        badge=None,
        tags=["开发工具", "自动发货"],
        warranty="首登保障",
        delivery_note="付款后自动发送 Cursor 账号信息",
        description="Cursor Pro 独立账号，适合需要 AI 编程助手的开发者。付款后自动交付账号信息，支持修改密码。",
        usage_steps=["下单支付", "在订单详情复制账号信息", "登录 cursor.com 并确认 Pro 状态"],
        faq=[{"q": "支持哪些设备？", "a": "Cursor 支持 Windows、macOS 与 Linux 客户端，登录同一账号即可使用。"}],
        variants=[{"label": "1个月", "months": 1, "price": "118.00", "original_price": "148.00"}],
        sort_order=6,
    )
    github = _product(
        slug="github-copilot",
        name="GitHub Copilot",
        subtitle="开发者会员服务 · 1个月",
        category=ProductCategory.DEVELOPER,
        brand="GitHub",
        logo_key="github",
        delivery_type=DeliveryType.ACCOUNT_CREDENTIALS,
        price="89.00",
        original_price="119.00",
        sold_count=321,
        badge=None,
        tags=["开发工具", "自动发货"],
        warranty="首登保障",
        delivery_note="付款后自动发送 GitHub 账号信息",
        description="GitHub Copilot 开发者会员账号，支持主流 IDE 插件。自动交付，开箱即用。",
        usage_steps=["下单支付", "复制账号信息", "在 IDE 中登录 GitHub Copilot"],
        faq=[{"q": "支持哪些 IDE？", "a": "支持 VS Code、JetBrains 系列、Visual Studio 等主流开发工具。"}],
        variants=[{"label": "1个月", "months": 1, "price": "89.00", "original_price": "119.00"}],
        sort_order=7,
    )
    midjourney = _product(
        slug="midjourney-standard",
        name="Midjourney",
        subtitle="1个月会员服务 · 标准版",
        category=ProductCategory.DESIGN,
        brand="Midjourney",
        logo_key="midjourney",
        delivery_type=DeliveryType.ACCOUNT_CREDENTIALS,
        price="128.00",
        original_price="158.00",
        sold_count=256,
        badge=None,
        tags=["设计创作", "自动发货"],
        warranty="首登保障",
        delivery_note="付款后自动发送 Midjourney 账号信息",
        description="Midjourney 标准会员账号，适合设计师与内容创作者。独立账号，交付即用。",
        usage_steps=["下单支付", "复制账号信息", "登录 Discord 或 Midjourney 网页版开始创作"],
        faq=[{"q": "如何开始生成图片？", "a": "登录交付的账号后进入 Midjourney 官方机器人或网页版即可开始创作。"}],
        variants=[{"label": "1个月", "months": 1, "price": "128.00", "original_price": "158.00"}],
        sort_order=8,
    )
    notion = _product(
        slug="notion-plus",
        name="Notion Plus",
        subtitle="效率软件订阅 · 1个月",
        category=ProductCategory.SOFTWARE,
        brand="Notion",
        logo_key="notion",
        delivery_type=DeliveryType.ACCOUNT_CREDENTIALS,
        price="68.00",
        original_price="98.00",
        sold_count=198,
        badge=None,
        tags=["效率工具", "自动发货"],
        warranty="首登保障",
        delivery_note="付款后自动发送 Notion 账号信息",
        description="Notion Plus 独立账号，解锁无限文件上传与团队协作能力。",
        usage_steps=["下单支付", "复制账号信息", "登录 Notion 并确认 Plus 权益"],
        faq=[{"q": "数据可以导出吗？", "a": "可以，Notion 支持将工作区内容导出为 Markdown 或 HTML。"}],
        variants=[{"label": "1个月", "months": 1, "price": "68.00", "original_price": "98.00"}],
        sort_order=9,
    )
    api_credit = _product(
        slug="api-credit-100",
        name="API 额度",
        subtitle="开发者 API 服务 · 100 额度",
        category=ProductCategory.API,
        brand="OpenAI API",
        logo_key="api",
        delivery_type=DeliveryType.ACTIVATION_CODE,
        price="99.00",
        original_price="129.00",
        sold_count=156,
        badge=None,
        tags=["开发者", "自动发货"],
        warranty="到账保障",
        delivery_note="付款后自动发放 API 额度兑换码",
        description="开发者 API 额度兑换码，适用于接入大模型 API 的开发与测试场景。",
        usage_steps=["下单支付", "复制兑换码", "前往对应平台兑换额度"],
        faq=[{"q": "额度有效期多久？", "a": "以兑换平台规则为准，建议兑换后尽快使用。"}],
        variants=[
            {"label": "100 额度", "months": 1, "price": "99.00", "original_price": "129.00", "sku_type": "API_CREDIT_100"}
        ],
        sort_order=10,
    )

    icebreaker = build_icebreaker()
    products = [
        icebreaker,
        build_sms_ai(),
        build_sms_universal(),
        chatgpt_recharge,
        claude_account,
        chatgpt_account,
        build_jit_account(),
        claude_recharge,
        warranty_recharge,
        cursor,
        github,
        midjourney,
        notion,
        api_credit,
    ]
    db.add_all(products)
    db.flush()

    # Activation-code stock. Quantities are intentionally generous so the
    # demo can run end-to-end without manual replenishment. Production
    # deployments should set SEED_DEMO_INVENTORY=false and import real stock.
    stock_count = 0
    account_count = 0
    if settings.seed_demo_inventory:
        stock_plan = {
            SkuType.CHATGPT_PLUS_1M: 120,
            SkuType.CHATGPT_PLUS_3M: 30,
            SkuType.CHATGPT_PLUS_12M: 12,
            SkuType.CLAUDE_PRO_1M: 60,
            SkuType.API_CREDIT_100: 30,
            SkuType.GENERIC_DIGITAL: 200,
            SkuType.SMS_VERIFY: 80,
        }
        seen: set[str] = set()
        for sku, count in stock_plan.items():
            for _ in range(count):
                code = generate_code()
                while code in seen:
                    code = generate_code()
                seen.add(code)
                db.add(
                    ActivationCode(
                        code=code,
                        sku_type=sku,
                        channel_mode=ChannelMode.UPSTREAM,
                        status=CodeStatus.UNUSED,
                        note="演示库存",
                    )
                )
        stock_count = sum(stock_plan.values())

        account_products = {
            "claude-pro-account": "claude",
            "chatgpt-plus-account": "chatgpt",
            "cursor-pro": "cursor",
            "github-copilot": "github",
            "midjourney-standard": "midjourney",
            "notion-plus": "notion",
        }
        for slug, prefix in account_products.items():
            product = next(item for item in products if item.slug == slug)
            for index in range(1, 7):
                email = f"demo.{prefix}.{index:03d}@moliply.test"
                payload = (
                    f"{email}----DemoPass!2026----backup.{prefix}.{index:03d}@moliply.test----2026-11-18"
                )
                db.add(
                    AccountInventory(
                        product_id=product.id,
                        label=mask_email(email),
                        payload_enc=encrypt_text(payload),
                        status=InventoryStatus.AVAILABLE,
                    )
                )
        account_count = len(account_products) * 6

        # The JIT product stocks free accounts (zero monthly cost) instead of
        # finished ones; the upgrade happens after each order is paid.
        jit_product = next(item for item in products if item.slug == "chatgpt-plus-jit-account")
        jit_product.fulfillment_strategy = FulfillmentStrategy.JIT_ACCOUNT_RECHARGE
        for index in range(1, 4):
            email = f"free.chatgpt.{index:03d}@moliply.test"
            db.add(
                FreeAccountPool(
                    product_id=jit_product.id,
                    email=email,
                    password_enc=encrypt_text("FreeDemoPass!2026"),
                    recovery_enc=encrypt_text(f"backup.free.{index:03d}@moliply.test"),
                    status=FreeAccountStatus.AVAILABLE,
                )
            )

        db.add_all(
            [
                Coupon(code="MOLI10", amount=Decimal("10.00"), min_amount=Decimal("100.00"), active=True),
                Coupon(code="WELCOME5", amount=Decimal("5.00"), min_amount=Decimal("50.00"), active=True),
            ]
        )

    db.commit()
    logger.info(
        "Seeded %s products, %s activation codes, %s account credentials",
        len(products),
        stock_count,
        account_count,
    )


GPT_PRO_PRODUCTS = [
    {
        "slug": "gpt-pro-100",
        "name": "GPT Pro 100",
        "subtitle": "OpenAI Pro 额度 · 100 美元档",
        "price": "786.00",
        "sku_type": SkuType.GPT_PRO_100,
        "base_sales_count": 96,
        "sort": 30,
    },
    {
        "slug": "gpt-pro-200",
        "name": "GPT Pro 200",
        "subtitle": "OpenAI Pro 额度 · 200 美元档",
        "price": "1499.00",
        "sku_type": SkuType.GPT_PRO_200,
        "base_sales_count": 74,
        "sort": 31,
    },
    {
        "slug": "gpt-pro-500",
        "name": "GPT Pro 500",
        "subtitle": "OpenAI Pro 额度 · 500 美元档",
        "price": "3599.00",
        "sku_type": SkuType.GPT_PRO_500,
        "base_sales_count": 52,
        "sort": 32,
    },
    {
        "slug": "codex-sms-us",
        "name": "Codex 美区接码",
        "subtitle": "美区号码代收验证码 · 单次",
        "price": "5.49",
        "sku_type": SkuType.CODEX_SMS_US,
        "base_sales_count": 188,
        "sort": 33,
    },
]


def upsert_gpt_pro_products(db: Session) -> int:
    """Add the GPT Pro tiers and the Codex SMS item, skipping existing slugs.

    Separate from ``seed_demo_data`` (which only runs on an empty catalogue) so
    live deployments can pick the new catalogue up without reseeding.
    """
    created = 0
    for spec in GPT_PRO_PRODUCTS:
        if db.query(Product.id).filter(Product.slug == spec["slug"]).first():
            continue
        sms = spec["sku_type"] is SkuType.CODEX_SMS_US
        product = Product(
            slug=spec["slug"],
            name=spec["name"],
            subtitle=spec["subtitle"],
            category=ProductCategory.AI_MEMBERSHIP,
            brand="OpenAI" if not sms else "Codex",
            logo_key="gpt",
            delivery_type=DeliveryType.ACTIVATION_CODE,
            price=Decimal(spec["price"]),
            base_sales_count=spec.get("base_sales_count", 0),
            badge="上新" if not sms else None,
            tags=["自动发货", "美区"] if sms else ["自动发货"],
            warranty="到账保障" if not sms else "单次有效",
            delivery_note=(
                "付款后发放激活码，前往充能中心粘贴 Session 完成充值"
                if not sms
                else "付款后发放接码卡密，按说明提交即可收码"
            ),
            description=(
                f"{spec['name']} 额度代充，付款后自动发放激活码，凭码在充能中心完成充值。"
                if not sms
                else "美区号码代收验证码服务，适合注册/验证 Codex 时使用，单次有效。"
            ),
            usage_steps=["下单支付", "复制激活码", "前往充能中心核销"],
            faq=[{"q": "多久到账？", "a": "通常 1-3 分钟，高峰期顺延，异常会转人工处理。"}],
            sort_order=spec["sort"],
        )
        product.variants = [
            ProductVariant(
                label=spec["name"],
                months=1,
                price=Decimal(spec["price"]),
                sku_type=spec["sku_type"],
                channel_mode=ChannelMode.UPSTREAM,
            )
        ]
        db.add(product)
        created += 1
    db.commit()
    return created


def upsert_gemini_products(db: Session, *, seed_inventory: bool | None = None) -> int:
    """Idempotently add the two Google Gemini Advanced products:
    1) ``gemini-advanced-family-1m``: 1-to-5 Google One AI Premium (2TB) Family Group invite via /redeem
    2) ``gemini-advanced-account``: Dedicated Google Gemini Advanced full-month account with 2FA TOTP secret
    """
    should_seed_inv = settings.seed_demo_inventory if seed_inventory is None else seed_inventory
    created = 0

    family_slug = "gemini-advanced-family-1m"
    family_prod = db.query(Product).filter(Product.slug == family_slug).first()
    if not family_prod:
        family_prod = _product(
            slug=family_slug,
            name="Google Gemini Advanced 个人号免密直升 · 2TB 家庭组车位",
            subtitle="填自己 Gmail 免密上车 · 享 Gemini 2.5 Pro + 2TB 云盘 · MOLI 激活码",
            category=ProductCategory.AI_MEMBERSHIP,
            brand="Google",
            logo_key="gemini",
            delivery_type=DeliveryType.ACTIVATION_CODE,
            price="49.00",
            original_price="145.00",
            sold_count=0,
            base_sales_count=410,
            badge="零封号推荐",
            tags=["免密直充自己号", "含 2TB Google One", "独立隐私不互通"],
            warranty="订阅周期内全程质保 · 掉车免费补邀",
            delivery_note="付款后自动发放 MOLI 激活码，前往充能中心填写您的 Gmail 邮箱即可收到官方家庭组邀请",
            description=(
                "通过 Google One AI Premium (2TB) 官方家庭组共享机制，直接将您自己原有的 Gmail 账号升级为 "
                "Gemini Advanced 会员。无需提供账号密码，聊天记录与云盘文件 100% 独立私密，0 封号风险。"
            ),
            usage_steps=[
                "下单支付获取 MOLI 激活码",
                "前往免密充能中心 (/redeem) 输入激活码并填写您的 Gmail 邮箱",
                "点击邮件或核销页给出的 Google Family 邀请链接确认加入，即刻生效",
            ],
            faq=[
                {
                    "q": "家庭组其他成员能看到我的 Gemini 聊天记录或云盘文件吗？",
                    "a": "完全看不到。Google 官方家庭组仅共享订阅权益与 2TB 总额度，每个人的聊天记录、邮件和云盘文件完全隔离。",
                },
                {
                    "q": "需要提供我的 Google 密码吗？",
                    "a": "不需要！只需在核销中心填写您的 Gmail 邮箱地址接收官方邀请即可。",
                },
            ],
            variants=[
                {
                    "label": "1 个月车位",
                    "months": 1,
                    "price": "49.00",
                    "original_price": "145.00",
                    "sku_type": "GEMINI_ADVANCED_1M",
                    "channel_mode": "HYBRID_SELF_FIRST",
                },
                {
                    "label": "3 个月车位",
                    "months": 3,
                    "price": "138.00",
                    "original_price": "435.00",
                    "sku_type": "GEMINI_ADVANCED_3M",
                    "channel_mode": "HYBRID_SELF_FIRST",
                },
                {
                    "label": "12 个月年付车位",
                    "months": 12,
                    "price": "499.00",
                    "original_price": "1740.00",
                    "sku_type": "GEMINI_ADVANCED_12M",
                    "channel_mode": "HYBRID_SELF_FIRST",
                },
            ],
            sort_order=5,
        )
        db.add(family_prod)
        db.flush()
        created += 1

        if should_seed_inv:
            for sku, cnt in (
                (SkuType.GEMINI_ADVANCED_1M, 30),
                (SkuType.GEMINI_ADVANCED_3M, 10),
                (SkuType.GEMINI_ADVANCED_12M, 6),
            ):
                for _ in range(cnt):
                    db.add(
                        ActivationCode(
                            code=generate_code(),
                            sku_type=sku,
                            channel_mode=ChannelMode.HYBRID_SELF_FIRST,
                            status=CodeStatus.UNUSED,
                            note="Gemini 家庭组演示库存",
                        )
                    )
            # Park 2 demo Google One AI Premium Family Host accounts (each has 5 seats = 10 customer capacity)
            for idx in range(1, 3):
                host_email = f"family.host.{idx:02d}@gmail.com"
                db.add(
                    FreeAccountPool(
                        product_id=family_prod.id,
                        email=host_email,
                        password_enc=encrypt_text("GoogleOneHost!2026"),
                        recovery_enc=encrypt_text(f"recovery.host.{idx:02d}@moliply.test"),
                        session_raw_enc=encrypt_text(f"https://families.google.com/join/promo?host={idx:02d}"),
                        note="Google One AI Premium 2TB 家庭主号 [seats:0/5]",
                        status=FreeAccountStatus.AVAILABLE,
                    )
                )

    account_slug = "gemini-advanced-account"
    account_prod = db.query(Product).filter(Product.slug == account_slug).first()
    if not account_prod:
        account_prod = _product(
            slug=account_slug,
            name="Google Gemini Advanced 独享满月成品号 · 带 2FA 自动取码",
            subtitle="美区高权重老 Gmail 底子 · 含 Gemini 2.5 Pro + 2TB · 订单页直接生成 2FA 验证码",
            category=ProductCategory.AI_MEMBERSHIP,
            brand="Google",
            logo_key="gemini",
            delivery_type=DeliveryType.ACCOUNT_CREDENTIALS,
            price="89.00",
            original_price="145.00",
            sold_count=0,
            base_sales_count=265,
            badge="独享成品号",
            tags=["美区老号防风控", "内置 2FA 动态取码", "已关自动续费"],
            warranty="30 天独享质保",
            delivery_note="付款后自动发放老 Gmail 账号、密码、辅助邮箱及 2FA 密钥，订单页可直接查看实时 6 位 2FA 验证码",
            description=(
                "采用满月以上美区高权重老 Gmail 账号 + 独立美区 VCC 开通 Google One AI Premium (Gemini Advanced)，"
                "已关闭次月自动续费。交付页内置 2FA 动态验证码实时生成器，无需安装身份验证器 App 即可一键复制 6 位登录验证码。"
            ),
            usage_steps=[
                "下单支付后在订单交付页查看 Gmail 账号与密码",
                "打开 gemini.google.com 输入账号密码登录",
                "当 Google 提示输入两步验证码 (2FA) 时，直接复制订单页实时刷新的 6 位动态验证码即可完成登录",
            ],
            faq=[
                {
                    "q": "登录时提示需要 Google Authenticator 两步验证怎么办？",
                    "a": "无需下载任何软件！本商城订单交付卡片已内置 2FA 动态码生成器，每 30 秒自动刷新 6 位验证码，点一下复制粘贴即可。",
                },
                {
                    "q": "可以修改密码和辅助邮箱吗？",
                    "a": "独享号归您个人使用。建议在新设备稳定登录 48 小时后再修改密码，以防触发 Google 异地风控。",
                },
            ],
            variants=[
                {
                    "label": "独享满月成品号（带 2FA）",
                    "months": 1,
                    "price": "89.00",
                    "original_price": "145.00",
                }
            ],
            sort_order=6,
        )
        db.add(account_prod)
        db.flush()
        created += 1

        if should_seed_inv:
            demo_totp_secrets = [
                "JBSWY3DPEHPK3PXP",
                "GEZDGNBVGY3TQOJQ",
                "MFRGGZDFMZTWQ2LK",
                "KRSXG5CTMVRXEZLU",
            ]
            for idx, secret in enumerate(demo_totp_secrets, start=1):
                email = f"gemini.pro.{idx:03d}@gmail.com"
                payload = f"{email}----GeminiPass!2026----recovery.gemini.{idx:03d}@moliply.test----{secret}"
                db.add(
                    AccountInventory(
                        product_id=account_prod.id,
                        label=mask_email(email),
                        payload_enc=encrypt_text(payload),
                        status=InventoryStatus.AVAILABLE,
                    )
                )

    if created:
        db.commit()
    return created


def upsert_relay_products(db: Session) -> int:
    """Idempotently ensure ready-to-sell api.moliply.shop Relay API Key credit packs exist."""
    specs = [
        (
            "api-relay-starter",
            "MOLIPLY API 中转体验包（$5 额度）",
            "直连 api.moliply.shop · 支持 Claude Code / Cursor / Gemini · 付款秒发 sk-moliply Key",
            "36.00",
            "45.00",
            "体验首选",
            14,
            ["Claude Code 原生", "Prompt Cache 0.1x", "零内容隐私日志"],
        ),
        (
            "api-relay-dev",
            "MOLIPLY API 中转开发者包（$20 额度）",
            "高性价比主力开发额度 · 支持拆分多把子 Key · 故障自动熔断无缝切换",
            "144.00",
            "168.00",
            "开发者热销",
            15,
            ["支持拆分多把子 Key", "Claude / GPT / Gemini", "不限期不过期"],
        ),
        (
            "api-relay-team",
            "MOLIPLY API 中转团队包（$50 额度）",
            "重度 Claude Code / 团队共享 · 高 RPM 并发配额 · 实时零内容用量账单",
            "360.00",
            "420.00",
            "团队高并发",
            16,
            ["高并发配额", "支持子 Key 限额分配", "全协议原生透传"],
        ),
    ]
    created = 0
    for slug, name, subtitle, price, orig, badge, sort_order, tags in specs:
        if db.query(Product).filter(Product.slug == slug).first() is not None:
            continue
        prod = _product(
            slug=slug,
            name=name,
            subtitle=subtitle,
            category=ProductCategory.API,
            brand="MOLIPLY API",
            logo_key="api",
            delivery_type=DeliveryType.ACCOUNT_CREDENTIALS,
            price=price,
            original_price=orig,
            sold_count=0,
            base_sales_count=128,
            badge=badge,
            tags=tags,
            warranty="余额长期有效 · 异常故障自动切换",
            delivery_note="付款成功后自动签发专属 sk-moliply-... API Key，附带 Claude Code / Cursor 一行接入命令，可在 api.moliply.shop 随时查余额、拆分子 Key 与在 Playground 实测。",
            description=(
                "直连 api.moliply.shop 原生透明 AI 中转平台。完整保留 Anthropic /v1/messages（Prompt Caching 0.1x 折扣计费）、"
                "OpenAI /v1/chat/completions 与 Gemini 原生协议，绝不存储任何对话正文，支持多渠道自动熔断降级。"
            ),
            usage_steps=[
                "下单付款后在订单页一键复制你的专属 sk-moliply-... API Key",
                "打开 api.moliply.shop 或在终端运行交付卡片中的 Claude Code / Cursor 配置命令",
                "随时在 api.moliply.shop 查看实时剩余额度、拆分独立项目子 Key 或在 Playground 测速",
            ],
            faq=[
                {"q": "支持 Claude Code 和 Cursor 吗？", "a": "100% 原生支持！Claude Code 直接配置 ANTHROPIC_BASE_URL=https://api.moliply.shop，Cursor 配置 https://api.moliply.shop/v1。"},
                {"q": "会记录我的代码或对话内容吗？", "a": "绝不记录。平台采用严格零内容遥测，仅统计 Token 数、缓存命中、首字延迟与费用。"},
            ],
            variants=[
                {
                    "label": name,
                    "months": 12,
                    "price": price,
                    "original_price": orig,
                    "sku_type": SkuType.API_CREDIT_100,
                }
            ],
            sort_order=sort_order,
        )
        prod.fulfillment_strategy = FulfillmentStrategy.RELAY_API_KEY
        db.add(prod)
        created += 1
    if created:
        db.commit()
    return created
