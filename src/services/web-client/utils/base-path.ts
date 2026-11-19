/**
 * Prefix an absolute app path with the build's base path, for the few places
 * that bypass the Next router (`window.location`, plain `<a href>`, `<img src>`).
 *
 * The base path is only set for a demo build hosted under a sub-path
 * (NEXT_PUBLIC_HORUS_BASE_PATH, e.g. GitHub Pages `/horus`). In every other
 * build it is empty and this returns `path` unchanged.
 */
export function withBasePath(path: string): string {
  const base = (process.env.NEXT_PUBLIC_HORUS_BASE_PATH ?? "").trim().replace(/\/+$/, "");
  if (!base || !path.startsWith("/")) return path;
  const prefix = base.startsWith("/") ? base : `/${base}`;
  return path === prefix || path.startsWith(`${prefix}/`) ? path : `${prefix}${path}`;
}
