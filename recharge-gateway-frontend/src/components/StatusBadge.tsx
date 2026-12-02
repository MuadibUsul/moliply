import { statusTone } from "@/lib/format";

const TONES: Record<string, string> = {
  success: "border-emerald-500/30 bg-emerald-500/12 text-emerald-700",
  warning: "border-amber-500/30 bg-amber-500/12 text-amber-700",
  danger: "border-rose-500/30 bg-rose-500/12 text-rose-700",
  muted: "border-[var(--line)] bg-[var(--panel-2)] text-[var(--ink-2)]",
  brand: "border-[#0284C7]/30 bg-[var(--mint)] text-[#062338]",
};

export function StatusBadge({ status, label }: { status: string; label: string }) {
  const tone = statusTone(status);
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 font-mono text-[11px] font-medium ${TONES[tone]}`}>
      <span className="h-1.5 w-1.5 rounded-full bg-current opacity-85" />
      {label}
    </span>
  );
}
