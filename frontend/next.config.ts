import type { NextConfig } from "next";

// The browser only ever talks to the Next.js origin; /api/* is proxied to FastAPI.
// That keeps the session cookie first-party and avoids CORS in the browser.
const apiUrl = process.env.API_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${apiUrl}/api/:path*` }];
  },
};

export default nextConfig;
