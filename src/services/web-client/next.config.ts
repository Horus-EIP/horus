import type { NextConfig } from "next";

/**
 * Demo mode (`NEXT_PUBLIC_HORUS_DEMO=1`): a static export of the web client that
 * runs with an in-browser fake backend (see lib/demo/README.md). It is only
 * used for the public demo; when the flag is off this file returns exactly the
 * normal configuration below.
 */
const isDemo = process.env.NEXT_PUBLIC_HORUS_DEMO === "1";

function demoBasePath(): string | undefined {
  const raw = process.env.NEXT_PUBLIC_HORUS_BASE_PATH?.trim().replace(/\/+$/, "");
  if (!raw) return undefined;
  return raw.startsWith("/") ? raw : `/${raw}`;
}

const nextConfig: NextConfig = {
  output: "standalone",
  reactStrictMode: true,
  /**
   * Skips 308 for page routes. `/api/*` (including `/api/orchestrator/...`) still
   * canonicalizes to no trailing slash, so the web client calls MAS paths without
   * a final `/` to avoid cached 308 + double round-trips.
   */
  skipTrailingSlashRedirect: true,
  /**
   * MAS is reached via `app/api/orchestrator/[[...path]]/route.ts` (server proxy with
   * redirect: "follow") instead of rewrites here — rewrites forward 307 Location:
   * http://mas:8000/... to the browser, which cannot resolve `mas`.
   */
};

const demoConfig: NextConfig = {
  reactStrictMode: true,
  output: "export",
  /** `/dashboard/index.html` works on any static host (GitHub Pages, Cloudflare Pages, a NAS). */
  trailingSlash: true,
  images: { unoptimized: true },
  basePath: demoBasePath(),
  /**
   * Route handlers (`app/api/**\/route.ts`) cannot be exported, and the demo
   * replaces them in the browser. Only `.tsx` files are routes in a demo build,
   * plus demo-only `*.demo.tsx` files (e.g. the static params of `tasks/[id]`).
   */
  pageExtensions: ["demo.tsx", "tsx"],
};

export default isDemo ? demoConfig : nextConfig;
