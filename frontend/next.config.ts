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
        // Production domain
        protocol: "https",
        hostname: "jvlangai.com",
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
