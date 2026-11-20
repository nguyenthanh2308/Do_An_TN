import type { NextConfig } from "next";

const apiProxyOrigin = process.env.API_PROXY_ORIGIN?.replace(/\/+$/, "");

const nextConfig: NextConfig = {
  async rewrites() {
    if (!apiProxyOrigin) return [];

    return [{
      source: "/api/v1/:path*",
      destination: `${apiProxyOrigin}/api/v1/:path*`,
    }];
  },
  experimental: {
    agentUpgrade: "security",
  },
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
