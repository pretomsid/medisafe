import type { NextConfig } from "next";
import { PHASE_DEVELOPMENT_SERVER } from "next/constants";

/**
 * MediSafe frontend.
 *
 * Production: a static export (`out/`) served by the Flask backend from the same origin, so the
 * Flask session cookie works without CORS. Static export cannot use rewrites, so the /api proxy
 * below only exists while running `next dev` (Flask must be running on BACKEND_URL).
 */
const BACKEND_URL = process.env.BACKEND_URL || "http://127.0.0.1:5000";

export default function config(phase: string): NextConfig {
  const base: NextConfig = {
    trailingSlash: true,
    images: { unoptimized: true },
    turbopack: {
      rules: {
        "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" },
      },
    },
  };
  if (phase === PHASE_DEVELOPMENT_SERVER) {
    return {
      ...base,
      async rewrites() {
        return [{ source: "/api/:path*", destination: `${BACKEND_URL}/api/:path*` }];
      },
    };
  }
  return { ...base, output: "export" };
}
