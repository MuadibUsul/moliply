"use client";

import { X } from "lucide-react";
import { useEffect, type ReactNode } from "react";

export function Modal({
  open,
  onClose,
  title,
  children,
  maxWidth = "max-w-lg",
}: {
  open: boolean;
  onClose: () => void;
  title?: string;
  children: ReactNode;
  maxWidth?: string;
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = previous;
    };
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-[10010] flex items-end justify-center bg-[#041422]/55 p-0 backdrop-blur-md sm:items-center sm:p-6"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
      role="dialog"
      aria-modal="true"
      aria-label={title || "弹窗"}
    >
      <div
        className={`relative max-h-[92vh] w-full ${maxWidth} overflow-y-auto rounded-t-[28px] border border-[var(--line)] bg-[var(--panel)] p-6 text-[var(--ink)] shadow-2xl sm:rounded-[28px] sm:p-7`}
      >
        <div className="mb-5 flex items-center justify-between gap-4">
          {title ? <h3 className="font-display text-2xl font-semibold text-[var(--ink)]">{title}</h3> : <span />}
          <button
            type="button"
            onClick={onClose}
            className="round-btn h-8 w-8"
            aria-label="关闭"
          >
            <X size={15} />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}
