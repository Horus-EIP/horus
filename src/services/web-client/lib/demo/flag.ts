/** True only in a demo build (`NEXT_PUBLIC_HORUS_DEMO=1`, inlined at build time). */
export const IS_DEMO = process.env.NEXT_PUBLIC_HORUS_DEMO === "1";

export const DEMO_LABEL = "Demo / Simulated";
