import Link from "next/link";
import { BrandLogo } from "@/components/BrandLogo";
import { BRAND, FOOTER_LINKS } from "@/config/brand";

export function SiteFooter() {
  return (
    <footer className="solais-footer mt-12">
      <div className="mx-auto max-w-[1200px]">
        <div className="grid gap-8 sm:grid-cols-2 lg:grid-cols-[1.4fr_1fr_1fr_1fr_1fr]">
          <div>
            <BrandLogo tone="light" />
            <div className="mt-2.5">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-[#7DD3FC]/25 bg-[#7DD3FC]/[0.08] px-2.5 py-0.5 font-mono text-[10.5px] uppercase tracking-[0.08em] text-[#BAE6FD]">
                A {BRAND.companyUpper} PRODUCT
              </span>
            </div>
            <p className="mt-3.5 max-w-[260px] text-[14px] leading-relaxed text-[#8AB6D0]">
              {BRAND.slogan}
              <br />
              {BRAND.subtitle} · 24 小时自动交付。
            </p>
          </div>

          <div>
            <p className="label-mono mb-2.5 text-[#7DD3FC]">STOREFRONT</p>
            <div className="grid gap-1.5 text-[14px]">
              <Link href="/products" className="text-[#8AB6D0] hover:text-white">全部商品</Link>
              <Link href="/products/category/ai-membership" className="text-[#8AB6D0] hover:text-white">AI 会员</Link>
              <Link href="/products/category/software" className="text-[#8AB6D0] hover:text-white">软件订阅</Link>
              <Link href="/products/category/digital" className="text-[#8AB6D0] hover:text-white">数字商品</Link>
            </div>
          </div>

          <div>
            <p className="label-mono mb-2.5 text-[#7DD3FC]">FULFILLMENT</p>
            <div className="grid gap-1.5 text-[14px]">
              <Link href="/redeem" className="text-[#8AB6D0] hover:text-white">自助充能中心</Link>
              <Link href="/orders" className="text-[#8AB6D0] hover:text-white">我的订单</Link>
              <Link href="/checkout" className="text-[#8AB6D0] hover:text-white">购物车结算</Link>
              <Link href="/status" className="text-[#8AB6D0] hover:text-white">系统运行状态</Link>
            </div>
          </div>

          <div>
            <p className="label-mono mb-2.5 text-[#7DD3FC]">SUPPORT</p>
            <div className="grid gap-1.5 text-[14px]">
              <Link href="/guides" className="text-[#8AB6D0] hover:text-white">实战指南</Link>
              {FOOTER_LINKS.map((link) => (
                <Link key={link.label} href={link.href} className="text-[#8AB6D0] hover:text-white">
                  {link.label}
                </Link>
              ))}
            </div>
          </div>

          <div>
            <p className="label-mono mb-2.5 text-[#7DD3FC]">ECOSYSTEM</p>
            <div className="grid gap-1.5 text-[14px]">
              <a href="https://moliply.com" target="_blank" rel="noreferrer" className="text-[#8AB6D0] hover:text-white">
                API 统一网关 ↗
              </a>
              <a href="https://moliply.com/models" target="_blank" rel="noreferrer" className="text-[#8AB6D0] hover:text-white">
                模型广场 (28+) ↗
              </a>
              <a href="https://moliply.com/workspace" target="_blank" rel="noreferrer" className="text-[#8AB6D0] hover:text-white">
                开发者控制台 ↗
              </a>
            </div>
          </div>
        </div>

        <div className="ft-watermark">MOLIPLY</div>

        <p className="mb-4 text-[11px] leading-relaxed text-[#6D9BB8]">
          {BRAND.nameEn} 由 {BRAND.companyName} 运营，提供正版软件订阅代付与数字商品自动交付服务，请确保在合法合规的网络环境下使用。
          商品页展示的会员价格与权益以对应服务商的官方政策为准；售后保障范围以商品说明及订单记录为准。
        </p>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#133852] pt-4 font-mono text-[11.5px] uppercase tracking-[0.06em] text-[#6D9BB8]">
          <span>© 2026 {BRAND.companyUpper} · MOLIPLY.SHOP × MOLIPLY.COM</span>
          <span>24H AUTO-DELIVERY · WECHAT · ALIPAY · STRIPE · USDT</span>
        </div>
      </div>
    </footer>
  );
}
