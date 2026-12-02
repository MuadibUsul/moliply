import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{ts,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        ink: {
          950: "#05080F",
          900: "#070C16",
          850: "#0A101D",
          800: "#0C1424",
          750: "#101A2E",
          700: "#142037",
          600: "#1B2A47",
        },
        brand: {
          200: "#072D47",
          300: "#0284C7",
          400: "#38BDF8",
          500: "#0284C7",
          600: "#072D47",
          700: "#052034",
        },
        electric: "#0284C7",
        aurora: "#38BDF8",
        coral: "#E11D48",
        ember: "#0284C7",
      },
      fontFamily: {
        sans: ["Outfit", "Noto Sans SC", "system-ui", "-apple-system", "sans-serif"],
        display: ["Instrument Serif", "Noto Serif SC", "Georgia", "serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
      boxShadow: {
        glow: "0 20px 50px -24px rgba(6, 35, 56, 0.22)",
        "glow-sm": "0 12px 28px -16px rgba(6, 35, 56, 0.18)",
        card: "inset 0 1px 0 rgba(255,255,255,0.85), 0 18px 44px -28px rgba(6, 35, 56, 0.14)",
        tile: "0 18px 44px -20px rgba(6, 35, 56, 0.28)",
      },
      borderRadius: {
        "4xl": "2rem",
      },
      keyframes: {
        "fade-up": {
          "0%": { opacity: "0", filter: "blur(8px)", transform: "translateY(8px)" },
          "100%": { opacity: "1", filter: "blur(0)", transform: "translateY(0)" },
        },
        float: {
          "0%, 100%": { transform: "translateY(0)" },
          "50%": { transform: "translateY(-10px)" },
        },
        "spin-slow": {
          "0%": { transform: "rotate(0deg)" },
          "100%": { transform: "rotate(360deg)" },
        },
        "solais-marquee": {
          "0%": { transform: "translate3d(0,0,0)" },
          "100%": { transform: "translate3d(-50%,0,0)" },
        },
      },
      animation: {
        "fade-up": "fade-up 0.65s cubic-bezier(0.2, 0.8, 0.2, 1) both",
        float: "float 7s ease-in-out infinite",
        "spin-slow": "spin-slow 28s linear infinite",
        marquee: "solais-marquee 34s linear infinite",
      },
    },
  },
  plugins: [],
};

export default config;
