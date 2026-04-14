import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "export",
  images: {
    unoptimized: true,
    remotePatterns: [
      {
        protocol: "http",
        hostname: "localhost",
        port: "8000",
      },
      {
        protocol: "http",
        hostname: "127.0.0.1",
        port: "8000",
      },
      {
        // cpolar tunnel (HTTP)
        protocol: "http",
        hostname: "**.cpolar.io",
      },
      {
        // cpolar tunnel (HTTPS)
        protocol: "https",
        hostname: "**.cpolar.io",
      },
      {
        // Any external domain
        protocol: "https",
        hostname: "**",
      },
    ],
  },
};

export default nextConfig;
