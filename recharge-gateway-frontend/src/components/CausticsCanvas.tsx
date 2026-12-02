"use client";

import { useEffect, useRef } from "react";

export function CausticsCanvas() {
  const ref = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const c = ref.current;
    if (!c) return;
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;

    const ctx = c.getContext("2d", { alpha: true });
    if (!ctx) return;

    const bubbles = Array.from({ length: 24 }, (_, i) => ({
      x: ((i * 97) % 1000) / 1000,
      y: ((i * 163) % 1000) / 1000,
      r: 0.8 + (i % 4) * 0.65,
      sp: 0.00045 + (i % 5) * 0.0002,
    }));

    let w = 600;
    let h = 360;
    let t = 0;
    let raf = 0;
    let visible = true;
    let started = false;

    const syncSize = () => {
      const rect = c.getBoundingClientRect();
      const nw = Math.max(320, Math.round((rect.width || 1200) * 0.5));
      const nh = Math.max(220, Math.round((rect.height || 700) * 0.5));
      if (c.width !== nw || c.height !== nh) {
        c.width = nw;
        c.height = nh;
      }
      w = nw;
      h = nh;
    };

    const draw = () => {
      if (!visible || document.hidden) {
        raf = 0;
        return;
      }
      ctx.clearRect(0, 0, w, h);

      for (let i = 0; i < 5; i++) {
        const cx = w * (0.22 + i * 0.13 + Math.sin(t * 0.7 + i) * 0.03);
        const grad = ctx.createLinearGradient(cx, 0, cx + Math.sin(t + i) * 45, h * 0.68);
        grad.addColorStop(0, "rgba(255, 255, 255, 0.22)");
        grad.addColorStop(0.5, "rgba(186, 238, 255, 0.08)");
        grad.addColorStop(1, "rgba(255, 255, 255, 0)");
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.moveTo(cx - 22, 0);
        ctx.lineTo(cx + 22, 0);
        ctx.lineTo(cx + 76 + Math.sin(t + i) * 20, h * 0.68);
        ctx.lineTo(cx - 76 + Math.sin(t + i) * 20, h * 0.68);
        ctx.closePath();
        ctx.fill();
      }

      ctx.strokeStyle = "rgba(255, 255, 255, 0.42)";
      ctx.lineWidth = 0.7;
      for (let idx = 0; idx < bubbles.length; idx++) {
        const b = bubbles[idx];
        b.y -= b.sp;
        if (b.y < 0) b.y = 1;
        const bx = (b.x + Math.sin(t * 1.4 + idx) * 0.01) * w;
        const by = b.y * h;
        ctx.beginPath();
        ctx.arc(bx, by, b.r, 0, Math.PI * 2);
        ctx.stroke();
      }

      t += 0.014;
      raf = window.requestAnimationFrame(draw);
    };

    const ensureLoop = () => {
      if (started && visible && !document.hidden && !raf) {
        raf = window.requestAnimationFrame(draw);
      }
    };

    const ro = new ResizeObserver(syncSize);
    ro.observe(c);

    const io = new IntersectionObserver(
      (entries) => {
        visible = entries[0]?.isIntersecting ?? true;
        ensureLoop();
      },
      { threshold: 0.01 }
    );
    io.observe(c);

    const onVis = () => ensureLoop();
    document.addEventListener("visibilitychange", onVis);

    const start = () => {
      syncSize();
      started = true;
      ensureLoop();
    };

    const idleId =
      typeof window.requestIdleCallback === "function"
        ? window.requestIdleCallback(start, { timeout: 300 })
        : window.setTimeout(start, 120);

    return () => {
      if (typeof window.cancelIdleCallback === "function" && typeof idleId === "number") {
        window.cancelIdleCallback(idleId);
      } else {
        window.clearTimeout(idleId as number);
      }
      if (raf) window.cancelAnimationFrame(raf);
      ro.disconnect();
      io.disconnect();
      document.removeEventListener("visibilitychange", onVis);
    };
  }, []);

  return <canvas ref={ref} className="pointer-events-none absolute inset-0 z-[1] h-full w-full opacity-65" />;
}
