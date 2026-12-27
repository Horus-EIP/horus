import { NextRequest, NextResponse } from "next/server";
import { requireAdmin } from "@/lib/server/require-admin";
import { monitoringIsOff, monitoringOff } from "@/lib/server/monitoring";

/**
 * BFF for distributed traces. Talks to Tempo server-side (admin-gated) and
 * normalizes its OTLP/JSON into a flat span list the UI can render as a
 * waterfall, so Grafana is no longer needed to inspect traces.
 *
 *   ?resource=search&service=<svc>&since=<key>&limit=<n>  → recent traces
 *   ?resource=trace&id=<traceID>                          → one trace's spans
 */
export const dynamic = "force-dynamic";

const tempoBase = (process.env.TEMPO_URL ?? "http://127.0.0.1:3200").replace(
  /\/$/,
  "",
);

const SERVICE_RE = /^[a-zA-Z0-9_.\-/]+$/;
const TRACE_ID_RE = /^[0-9a-fA-F]{1,32}$/;

const SINCE_PRESETS: Record<string, number> = {
  "15m": 15 * 60,
  "1h": 60 * 60,
  "6h": 6 * 60 * 60,
  "24h": 24 * 60 * 60,
};

const NS_PER_MS = 1_000_000;

const TEMPO_FETCH_LIMIT = 1000;

// ---- OTLP/JSON shapes (only the fields we use) ----
interface TempoTrace {
  traceID?: string;
  rootServiceName?: string;
  rootTraceName?: string;
  startTimeUnixNano?: string;
  durationMs?: number;
}

interface OtlpKeyValue {
  key?: string;
  value?: { stringValue?: string };
}
interface OtlpSpan {
  spanId?: string;
  parentSpanId?: string;
  name?: string;
  startTimeUnixNano?: string;
  endTimeUnixNano?: string;
}
interface OtlpScopeSpans {
  spans?: OtlpSpan[];
}
interface OtlpBatch {
  resource?: { attributes?: OtlpKeyValue[] };
  scopeSpans?: OtlpScopeSpans[];
  instrumentationLibrarySpans?: OtlpScopeSpans[];
}

function serviceNameOf(batch: OtlpBatch): string {
  const attr = batch.resource?.attributes?.find(
    (a) => a.key === "service.name",
  );
  return attr?.value?.stringValue ?? "unknown";
}

// ---- Search: recent traces ----
async function searchTraces(searchParams: URLSearchParams): Promise<Response> {
  const service = (searchParams.get("service") ?? "").trim();
  if (service && !SERVICE_RE.test(service)) {
    return NextResponse.json(
      { error: "Invalid service filter." },
      { status: 400 },
    );
  }
  const since =
    SINCE_PRESETS[searchParams.get("since") ?? "1h"] ?? SINCE_PRESETS["1h"];
  const limitRaw = Number.parseInt(searchParams.get("limit") ?? "20", 10);
  const limit = Number.isFinite(limitRaw)
    ? Math.min(Math.max(limitRaw, 1), 100)
    : 20;

  const traceql = service ? `{ resource.service.name = "${service}" }` : "{}";
  const now = Math.floor(Date.now() / 1000);
  const start = now - since;
  const end = now + 1;

  async function searchWindow(
    start: number,
    end: number,
    needed: number,
  ): Promise<TempoTrace[]> {
    const url = new URL(`${tempoBase}/api/search`);
    url.searchParams.set("q", traceql);
    url.searchParams.set("start", String(start));
    url.searchParams.set("end", String(end));
    url.searchParams.set("limit", String(TEMPO_FETCH_LIMIT));

    const res = await fetch(url.toString(), { redirect: "follow" });
    if (!res.ok) {
      throw new Error(`Trace search failed (${res.status}).`);
    }
    const body = (await res.json()) as { traces?: TempoTrace[] };
    const found = body.traces ?? [];
    if (found.length < TEMPO_FETCH_LIMIT) {
      // Tempo also returns traces overlapping the window whose root started
      // earlier. Assign each trace to the window containing its start time.
      return found.filter((trace) => {
        const time = BigInt(trace.startTimeUnixNano ?? "0");
        return (
          time >= BigInt(start) * BigInt(1_000_000_000) &&
          time < BigInt(end) * BigInt(1_000_000_000)
        );
      });
    }
    if (end - start <= 1) {
      throw new Error(
        "Too many traces in one second to determine the newest traces.",
      );
    }

    // Tempo can truncate before sorting. Complete the newer half first and
    // search the older half only if it cannot fill the requested page.
    const middle = Math.floor((start + end) / 2);
    const newer = await searchWindow(middle, end, needed);
    const newerCount = new Set(newer.map((trace) => trace.traceID)).size;
    if (newerCount >= needed) return newer;
    return [
      ...newer,
      ...(await searchWindow(start, middle, needed - newerCount)),
    ];
  }

  let found: TempoTrace[];
  try {
    found = await searchWindow(start, end, limit);
  } catch (error) {
    return NextResponse.json(
      {
        error:
          error instanceof Error ? error.message : "Trace store unreachable.",
      },
      { status: 502 },
    );
  }

  const unique = [
    ...new Map(found.map((trace) => [trace.traceID, trace])).values(),
  ];
  unique.sort((a, b) => {
    const aTime = BigInt(a.startTimeUnixNano ?? "0");
    const bTime = BigInt(b.startTimeUnixNano ?? "0");
    if (aTime === bTime)
      return (a.traceID ?? "").localeCompare(b.traceID ?? "");
    return aTime > bTime ? -1 : 1;
  });
  const traces = unique.slice(0, limit).map((t) => ({
    traceID: t.traceID ?? "",
    rootService: t.rootServiceName ?? "unknown",
    rootName: t.rootTraceName ?? "",
    startMs: t.startTimeUnixNano
      ? Number(BigInt(t.startTimeUnixNano) / BigInt(NS_PER_MS))
      : 0,
    durationMs: t.durationMs ?? 0,
  }));
  return NextResponse.json({ traces });
}

// ---- Detail: one trace's spans, normalized for a waterfall ----
async function getTrace(id: string): Promise<Response> {
  if (!TRACE_ID_RE.test(id)) {
    return NextResponse.json({ error: "Invalid trace id." }, { status: 400 });
  }

  let res: Response;
  try {
    res = await fetch(`${tempoBase}/api/traces/${id}`, {
      headers: { Accept: "application/json" },
      redirect: "follow",
    });
  } catch {
    return NextResponse.json(
      { error: "Trace store unreachable." },
      { status: 502 },
    );
  }
  if (res.status === 404) {
    return NextResponse.json({ error: "Trace not found." }, { status: 404 });
  }
  if (!res.ok) {
    return NextResponse.json(
      { error: `Trace fetch failed (${res.status}).` },
      { status: 502 },
    );
  }

  const body = (await res.json().catch(() => null)) as {
    batches?: OtlpBatch[];
  } | null;
  const batches = body?.batches ?? [];

  type Raw = {
    spanId: string;
    parentId: string;
    name: string;
    service: string;
    startNs: bigint;
    endNs: bigint;
  };
  const raw: Raw[] = [];
  for (const batch of batches) {
    const service = serviceNameOf(batch);
    const scopes = batch.scopeSpans ?? batch.instrumentationLibrarySpans ?? [];
    for (const scope of scopes) {
      for (const span of scope.spans ?? []) {
        if (!span.startTimeUnixNano || !span.endTimeUnixNano) continue;
        raw.push({
          spanId: span.spanId ?? "",
          parentId: span.parentSpanId ?? "",
          name: span.name ?? "(unnamed)",
          service,
          startNs: BigInt(span.startTimeUnixNano),
          endNs: BigInt(span.endTimeUnixNano),
        });
      }
    }
  }

  if (raw.length === 0) {
    return NextResponse.json({ spans: [], durationMs: 0 });
  }

  let traceStart = raw[0].startNs;
  let traceEnd = raw[0].endNs;
  for (const s of raw) {
    if (s.startNs < traceStart) traceStart = s.startNs;
    if (s.endNs > traceEnd) traceEnd = s.endNs;
  }

  const byId = new Map(raw.map((s) => [s.spanId, s]));
  const depthOf = (s: Raw): number => {
    let depth = 0;
    let cur = s.parentId;
    const seen = new Set<string>();
    while (cur && byId.has(cur) && !seen.has(cur)) {
      seen.add(cur);
      depth += 1;
      cur = byId.get(cur)!.parentId;
    }
    return depth;
  };

  // Relative offsets/durations are small (a trace spans ms–s), so Number() is safe.
  const spans = raw
    .map((s) => ({
      spanId: s.spanId,
      parentId: s.parentId,
      name: s.name,
      service: s.service,
      offsetMs: Number(s.startNs - traceStart) / NS_PER_MS,
      durationMs: Number(s.endNs - s.startNs) / NS_PER_MS,
      depth: depthOf(s),
    }))
    .sort((a, b) => a.offsetMs - b.offsetMs);

  return NextResponse.json({
    spans,
    durationMs: Number(traceEnd - traceStart) / NS_PER_MS,
  });
}

export async function GET(request: NextRequest): Promise<Response> {
  const guard = await requireAdmin(request);
  if (!guard.ok) return guard.response;
  if (monitoringIsOff()) return monitoringOff();

  const { searchParams } = new URL(request.url);
  const resource = searchParams.get("resource") ?? "search";

  if (resource === "trace") {
    const id = (searchParams.get("id") ?? "").trim();
    if (!id)
      return NextResponse.json({ error: "Missing trace id." }, { status: 400 });
    return getTrace(id);
  }

  return searchTraces(searchParams);
}
