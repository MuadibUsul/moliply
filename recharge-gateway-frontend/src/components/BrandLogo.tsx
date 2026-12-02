import Link from "next/link";

export function BrandLogo({
  compact = false,
  tone = "auto",
}: {
  compact?: boolean;
  tone?: "auto" | "light";
}) {
  const colorCls = tone === "light" ? "text-[#F0FAFF]" : "text-[var(--ink)]";
  return (
    <Link
      href="/"
      className={`inline-flex items-center gap-2.5 whitespace-nowrap font-semibold tracking-[0.04em] ${colorCls}`}
      aria-label="MOLIPLY 首页"
    >
      <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" className="shrink-0">
        <path d="M3 7.5 7.5 3h3.2L3 10.7V7.5zm0 6.2L13.7 3h3.2L3 16.9v-3.2zM4.8 21 21 4.8V8L8 21H4.8zm6.2 0L21 11v3.2L14.2 21H11zm6.3 0L21 17.3V21h-3.7z" />
      </svg>
      {!compact && <span className="text-[16px]">MOLIPLY</span>}
    </Link>
  );
}
