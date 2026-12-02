/** @type {import('next').NextConfig} */
const apiTarget = process.env.API_PROXY_TARGET || "http://127.0.0.1:8000";

const nextConfig = {
  output: "standalone",
  reactStrictMode: true,
  poweredByHeader: false,
  typescript: {
    // Allow skipping redundant in-container tsc when CI/local already ran `npx tsc --noEmit`.
    ignoreBuildErrors: process.env.SKIP_NEXT_TYPECHECK === "1",
  },
  async headers() {
    return [
      {
        source: "/characters/:path*",
        headers: [
          { key: "Cache-Control", value: "public, max-age=31536000, immutable" },
        ],
      },
      {
        source: "/fonts/:path*",
        headers: [
          { key: "Cache-Control", value: "public, max-age=31536000, immutable" },
        ],
      },
    ];
  },
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${apiTarget}/api/:path*`,
      },
      {
        source: "/cce/:path*",
        destination: `${apiTarget}/cce/:path*`,
      },
      {
        source: "/healthz",
        destination: `${apiTarget}/healthz`,
      },
      {
        source: "/readyz",
        destination: `${apiTarget}/readyz`,
      },
    ];
  },
};

export default nextConfig;
