import type { ReactNode } from "react";
import { allDemoTaskIds } from "@/lib/demo/task-ids";

/**
 * Demo builds only (`pageExtensions` includes `demo.tsx` only when
 * NEXT_PUBLIC_HORUS_DEMO=1; the normal build ignores this file). A static
 * export needs every `/tasks/<id>/` page listed up front.
 */
export function generateStaticParams() {
  return allDemoTaskIds().map((id) => ({ id }));
}

export const dynamicParams = false;

export default function DemoTaskLayout({ children }: { children: ReactNode }) {
  return children;
}
