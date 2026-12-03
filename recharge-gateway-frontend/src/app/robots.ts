import type { MetadataRoute } from "next";

const DISALLOW_PRIVATE = ["/admin", "/api/", "/cce/", "/pay/", "/checkout", "/orders"];

const AI_SEARCH_BOTS = [
  "OAI-SearchBot",
  "ChatGPT-User",
  "GPTBot",
  "Claude-SearchBot",
  "Claude-User",
  "ClaudeBot",
  "PerplexityBot",
  "Google-Extended",
  "Applebot-Extended",
  "DuckAssistBot",
];

export default function robots(): MetadataRoute.Robots {
  const baseKey = "NEXT_PUBLIC_STORE_URL";
  const base = (process.env[baseKey] || "https://moliply.shop").replace(/\/$/, "");
  return {
    rules: [
      {
        userAgent: "*",
        allow: "/",
        disallow: DISALLOW_PRIVATE,
      },
      {
        userAgent: AI_SEARCH_BOTS,
        allow: ["/", "/llms.txt", "/llms-full.txt"],
        disallow: DISALLOW_PRIVATE,
      },
    ],
    sitemap: `${base}/sitemap.xml`,
    host: base,
  };
}
