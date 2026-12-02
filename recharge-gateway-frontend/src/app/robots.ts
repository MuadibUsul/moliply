import type { MetadataRoute } from "next";

export default function robots(): MetadataRoute.Robots {
  const baseKey = "NEXT_PUBLIC_STORE_URL";
  const base = (process.env[baseKey] || "https://moliply.shop").replace(/\/$/, "");
  return {
    rules: [
      {
        userAgent: "*",
        allow: "/",
        disallow: ["/admin", "/api/", "/pay/"],
      },
    ],
    sitemap: `${base}/sitemap.xml`,
    host: base,
  };
}
