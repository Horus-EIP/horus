import { afterEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";

import { GET as tracesRoute } from "@/app/api/traces/route";

vi.mock("@/lib/server/require-admin", () => ({
  requireAdmin: vi.fn(async () => ({ ok: true })),
}));

function tempoTrace(id: string, startMs: number) {
  return {
    traceID: id,
    rootServiceName: "mas",
    rootTraceName: "POST",
    startTimeUnixNano: String(BigInt(startMs) * BigInt(1_000_000)),
    durationMs: 10,
  };
}

describe("GET /api/traces?resource=search", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.useRealTimers();
  });

  it("returns the newest traces even when Tempo returns the oldest first", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-01-01T00:15:00Z"));
    const now = Date.now();
    const upstream = Array.from({ length: 5 }, (_, i) =>
      tempoTrace(`t${i}`, now - 1000 + i),
    );
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response(JSON.stringify({ traces: upstream })));

    const res = await tracesRoute(
      new NextRequest(
        "http://localhost/api/traces?resource=search&since=15m&limit=2",
        {
          headers: { authorization: "Bearer admin" },
        },
      ),
    );
    const body = (await res.json()) as { traces: Array<{ traceID: string }> };

    expect(body.traces.map((t) => t.traceID)).toEqual(["t4", "t3"]);
    const url = new URL(String(fetchSpy.mock.calls[0][0]));
    expect(Number(url.searchParams.get("limit"))).toBeGreaterThan(2);
  });

  it("subdivides saturated windows instead of selecting from truncated results", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-01-01T00:15:00Z"));
    const now = Math.floor(Date.now() / 1000);
    const traces = [
      ...Array.from({ length: 1000 }, (_, i) =>
        tempoTrace(`old${i}`, (now - 800) * 1000 + i),
      ),
      tempoTrace("newest", (now - 1) * 1000),
    ];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = new URL(String(input));
      const start = Number(url.searchParams.get("start")) * 1000;
      const end = Number(url.searchParams.get("end")) * 1000;
      return new Response(
        JSON.stringify({
          traces: traces
            .filter((t) => {
              const time = Number(
                BigInt(t.startTimeUnixNano) / BigInt(1_000_000),
              );
              return time >= start && time < end;
            })
            .slice(0, 1000),
        }),
      );
    });

    const res = await tracesRoute(
      new NextRequest(
        "http://localhost/api/traces?resource=search&since=15m&limit=1",
      ),
    );
    const body = await res.json();
    expect(body.traces.map((t: { traceID: string }) => t.traceID)).toEqual([
      "newest",
    ]);
  });

  it("does not mistake an overlapping older trace for a result in the newer window", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-01-01T00:15:00Z"));
    const now = Math.floor(Date.now() / 1000);
    const overlap = tempoTrace("overlap", (now - 800) * 1000);
    const newer = tempoTrace("newer", (now - 500) * 1000);
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = new URL(String(input));
      const start = Number(url.searchParams.get("start"));
      const end = Number(url.searchParams.get("end"));
      const traces =
        start === now - 900 && end === now + 1
          ? Array.from({ length: 1000 }, (_, i) =>
              tempoTrace(`t${i}`, (now - 800) * 1000),
            )
          : start > now - 500
            ? [overlap]
            : [overlap, newer];
      return new Response(JSON.stringify({ traces }));
    });

    const res = await tracesRoute(
      new NextRequest(
        "http://localhost/api/traces?resource=search&since=15m&limit=1",
      ),
    );
    const body = await res.json();
    expect(body.traces.map((t: { traceID: string }) => t.traceID)).toEqual([
      "newer",
    ]);
  });

  it("reports an overloaded one-second window instead of returning an arbitrary page", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-01-01T00:15:00Z"));
    const now = Math.floor(Date.now() / 1000);
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = new URL(String(input));
      const start = Number(url.searchParams.get("start"));
      const end = Number(url.searchParams.get("end"));
      const traces =
        start <= now && now < end
          ? Array.from({ length: 1000 }, (_, i) =>
              tempoTrace(`t${i}`, now * 1000 + i),
            )
          : [];
      return new Response(JSON.stringify({ traces }));
    });
    const res = await tracesRoute(
      new NextRequest(
        "http://localhost/api/traces?resource=search&since=15m&limit=1",
      ),
    );
    expect(res.status).toBe(502);
    expect((await res.json()).error).toContain("Too many traces");
  });

  it("asks the older half only for the traces still missing", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-01-01T00:15:00Z"));
    const now = Math.floor(Date.now() / 1000);
    const traces = [
      ...Array.from({ length: 40 }, (_, i) =>
        tempoTrace(`n${i}`, (now - 10 - i) * 1000),
      ),
      ...Array.from({ length: 20 }, (_, i) =>
        tempoTrace(`q${i}`, (now - 500 - i) * 1000),
      ),
      ...Array.from({ length: 1000 }, (_, i) =>
        tempoTrace(`crowd${i}`, (now - 800) * 1000 + i),
      ),
    ];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = new URL(String(input));
      const start = Number(url.searchParams.get("start")) * 1000;
      const end = Number(url.searchParams.get("end")) * 1000;
      return new Response(
        JSON.stringify({
          traces: traces
            .filter((t) => {
              const time = Number(
                BigInt(t.startTimeUnixNano) / BigInt(1_000_000),
              );
              return time >= start && time < end;
            })
            .slice(0, 1000),
        }),
      );
    });

    const res = await tracesRoute(
      new NextRequest(
        "http://localhost/api/traces?resource=search&since=15m&limit=50",
      ),
    );
    expect(res.status).toBe(200);
    const body = (await res.json()) as { traces: Array<{ traceID: string }> };
    expect(body.traces.map((t) => t.traceID)).toEqual([
      ...Array.from({ length: 40 }, (_, i) => `n${i}`),
      ...Array.from({ length: 10 }, (_, i) => `q${i}`),
    ]);
  });
});
