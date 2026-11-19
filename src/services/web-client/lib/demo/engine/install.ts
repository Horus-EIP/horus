/**
 * Installs the browser fakes (demo builds only): `fetch`, `XMLHttpRequest`
 * and `WebSocket`. Requests the real app makes to MAS, the knowledge store or
 * the observability route handlers are answered by the fake backend; any other
 * cross-origin request is blocked, so the demo never reaches a real server.
 * Same-origin static files (`/_next/…`, RSC payloads) pass through.
 */
import { config } from "@/utils/config";
import {
  handleKnowledgeStore,
  handleMas,
  handleRouteHandler,
  storeUploadedFiles,
  type DemoRequest,
  type DemoResponse,
} from "@/lib/demo/engine/backend";
import { DemoChatSocket, isDemoChatSocketUrl } from "@/lib/demo/engine/socket";

const ORCHESTRATOR_PREFIX = "/api/orchestrator";
const ROUTE_HANDLERS = new Set(["/api/logs", "/api/metrics", "/api/traces", "/api/monitoring", "/api/health"]);
const LATENCY_MS = 90;

type Target = { service: "mas" | "ks" | "route"; path: string; query: URLSearchParams } | { service: "pass" } | { service: "block" };

let installed = false;

function basePath(): string {
  return (process.env.NEXT_PUBLIC_HORUS_BASE_PATH ?? "").trim().replace(/\/+$/, "");
}

function knowledgeStoreBase(): URL | null {
  try {
    return new URL(`${config.knowledgeStoreUrl.replace(/\/$/, "")}${config.knowledgeStoreApiPrefix}`, window.location.href);
  } catch {
    return null;
  }
}

/** Knowledge-store endpoints the web client calls (relative to its base). */
const KS_PATH = /^\/(file|categories|smart-search|doc-[\w.-]+)\/?$/;

export function classifyUrl(raw: string): Target {
  const url = new URL(raw, window.location.href);
  const sameOrigin = url.origin === window.location.origin;
  let path = url.pathname;
  const base = basePath();
  if (sameOrigin && base && (path === base || path.startsWith(`${base}/`))) path = path.slice(base.length) || "/";
  if (sameOrigin && (path === ORCHESTRATOR_PREFIX || path.startsWith(`${ORCHESTRATOR_PREFIX}/`))) {
    return { service: "mas", path: path.slice(ORCHESTRATOR_PREFIX.length).replace(/\/+$/, "") || "/", query: url.searchParams };
  }
  if (sameOrigin && ROUTE_HANDLERS.has(path.replace(/\/+$/, ""))) {
    return { service: "route", path: path.replace(/\/+$/, ""), query: url.searchParams };
  }
  // The knowledge store may share the page's origin (e.g. a static server on
  // :8080, the store's default port), so only its own endpoints are matched.
  const ks = knowledgeStoreBase();
  if (ks && url.origin === ks.origin) {
    const prefix = ks.pathname.replace(/\/$/, "");
    const rest = prefix && url.pathname.startsWith(prefix) ? url.pathname.slice(prefix.length) : url.pathname;
    if (KS_PATH.test(rest)) return { service: "ks", path: rest.replace(/\/$/, ""), query: url.searchParams };
  }
  return sameOrigin ? { service: "pass" } : { service: "block" };
}

function parseBody(body: BodyInit | null | undefined): unknown {
  if (body === null || body === undefined) return undefined;
  if (typeof body === "string") {
    try {
      return JSON.parse(body) as unknown;
    } catch {
      return body;
    }
  }
  if (body instanceof URLSearchParams) return body;
  return body;
}

function answer(target: Extract<Target, { path: string }>, method: string, body: unknown): DemoResponse {
  const req: DemoRequest = { method: method.toUpperCase(), path: target.path, query: target.query, body };
  try {
    if (target.service === "mas") return handleMas(req);
    if (target.service === "ks") return handleKnowledgeStore(req);
    return handleRouteHandler(req);
  } catch (error) {
    console.error("[horus-demo] fake backend error", error);
    return { status: 500, body: { detail: "Demo: simulated server error." } };
  }
}

function toResponse(res: DemoResponse): Response {
  return new Response(res.body === undefined ? null : JSON.stringify(res.body), {
    status: res.status,
    headers: { "Content-Type": "application/json", "X-Horus-Demo": "simulated" },
  });
}

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function installFetch(): void {
  const realFetch = window.fetch.bind(window);
  window.fetch = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const raw = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const target = classifyUrl(raw);
    if (target.service === "pass") return realFetch(input, init);
    if (target.service === "block") {
      console.warn(`[horus-demo] blocked a request to ${new URL(raw, window.location.href).origin}: the demo never calls a real server.`);
      return new Response(JSON.stringify({ error: "Blocked in the demo." }), { status: 503 });
    }
    const signal = init?.signal ?? (input instanceof Request ? input.signal : undefined);
    if (signal?.aborted) throw new DOMException("Aborted", "AbortError");
    const method = init?.method ?? (input instanceof Request ? input.method : "GET");
    const body = parseBody(init?.body);
    await delay(LATENCY_MS);
    if (signal?.aborted) throw new DOMException("Aborted", "AbortError");
    return toResponse(answer(target, method, body));
  };
}

/** XMLHttpRequest stand-in: only the knowledge-store upload uses XHR. */
class DemoXMLHttpRequest extends EventTarget {
  static readonly UNSENT = 0;
  static readonly OPENED = 1;
  static readonly HEADERS_RECEIVED = 2;
  static readonly LOADING = 3;
  static readonly DONE = 4;
  readonly upload = new EventTarget();
  readyState = 0;
  status = 0;
  statusText = "";
  responseText = "";
  response: unknown = "";
  timeout = 0;
  responseType: XMLHttpRequestResponseType = "";
  withCredentials = false;
  private method = "GET";
  private url = "";

  open(method: string, url: string | URL): void {
    this.method = method.toUpperCase();
    this.url = String(url);
    this.readyState = 1;
  }

  setRequestHeader(name: string, value: string): void {
    void name;
    void value;
  }

  getResponseHeader(): string | null {
    return "application/json";
  }

  abort(): void {
    this.dispatchEvent(new Event("abort"));
  }

  send(body?: Document | XMLHttpRequestBodyInit | null): void {
    void this.run(body ?? null);
  }

  private async run(body: Document | XMLHttpRequestBodyInit | null): Promise<void> {
    const target = classifyUrl(this.url);
    if (target.service !== "ks") {
      console.warn("[horus-demo] blocked an XMLHttpRequest: the demo never calls a real server.");
      this.dispatchEvent(new Event("error"));
      return;
    }
    let responseBody: unknown;
    let status = 200;
    if (this.method === "POST" && target.path === "/file" && body instanceof FormData) {
      const files = body.getAll("files").filter((f): f is File => f instanceof File);
      const total = files.reduce((n, f) => n + f.size, 0) || 1;
      for (let i = 1; i <= 5; i++) {
        await delay(160);
        this.upload.dispatchEvent(new ProgressEvent("progress", { lengthComputable: true, loaded: Math.round((total * i) / 5), total }));
      }
      this.upload.dispatchEvent(new ProgressEvent("load", { lengthComputable: true, loaded: total, total }));
      await delay(700); // "processing": the in-browser analysis
      responseBody = await storeUploadedFiles(files);
    } else {
      const res = answer(target, this.method, typeof body === "string" ? parseBody(body) : body);
      status = res.status;
      responseBody = res.body;
    }
    this.status = status;
    this.statusText = status === 200 ? "OK" : "Error";
    this.responseText = JSON.stringify(responseBody);
    this.response = this.responseText;
    this.readyState = 4;
    this.dispatchEvent(new Event("readystatechange"));
    this.dispatchEvent(new ProgressEvent("load"));
    this.dispatchEvent(new ProgressEvent("loadend"));
  }
}

function installXhr(): void {
  window.XMLHttpRequest = DemoXMLHttpRequest as unknown as typeof XMLHttpRequest;
}

function installWebSocket(): void {
  const RealWebSocket = window.WebSocket;
  function DemoWebSocket(url: string | URL, protocols?: string | string[]): WebSocket {
    const href = String(url);
    if (isDemoChatSocketUrl(href)) return new DemoChatSocket(href) as unknown as WebSocket;
    return new RealWebSocket(url, protocols);
  }
  Object.assign(DemoWebSocket, { CONNECTING: 0, OPEN: 1, CLOSING: 2, CLOSED: 3 });
  DemoWebSocket.prototype = RealWebSocket.prototype;
  window.WebSocket = DemoWebSocket as unknown as typeof WebSocket;
}

export function installBrowserFakes(): void {
  if (installed || typeof window === "undefined") return;
  installed = true;
  installFetch();
  installXhr();
  installWebSocket();
}
