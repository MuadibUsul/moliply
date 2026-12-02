import { CartProvider } from "@/lib/cart";
import { CartDrawer } from "@/components/CartDrawer";
import { CartToast } from "@/components/CartToast";
import { MobileTabBar } from "@/components/MobileTabBar";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";

export default function StoreLayout({ children }: { children: React.ReactNode }) {
  return (
    <CartProvider>
      <div className="store-shell flex min-h-screen flex-col">
        {/* PERSISTENT 10PX GLACIAL ICE BEZEL & CONCAVE CORNERS (1:1 MOLIPLY.COM) */}
        <div className="site-frame-top" />
        <div className="site-frame-bottom" />
        <div className="site-frame-left" />
        <div className="site-frame-right" />
        <svg className="site-corner tl" viewBox="0 0 50 50" aria-hidden="true">
          <path fill="currentColor" d="M0 0h50C22.4 0 0 22.4 0 50V0z" />
        </svg>
        <svg className="site-corner tr" viewBox="0 0 50 50" aria-hidden="true">
          <path fill="currentColor" d="M0 0h50C22.4 0 0 22.4 0 50V0z" />
        </svg>
        <svg className="site-corner br" viewBox="0 0 50 50" aria-hidden="true">
          <path fill="currentColor" d="M0 0h50C22.4 0 0 22.4 0 50V0z" />
        </svg>
        <svg className="site-corner bl" viewBox="0 0 50 50" aria-hidden="true">
          <path fill="currentColor" d="M0 0h50C22.4 0 0 22.4 0 50V0z" />
        </svg>

        <SiteHeader />
        <main className="flex-1 pb-20 min-[861px]:pb-0">{children}</main>
        <SiteFooter />
        <MobileTabBar />
        <CartDrawer />
        <CartToast />
      </div>
    </CartProvider>
  );
}
