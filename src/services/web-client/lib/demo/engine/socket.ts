/**
 * Stand-in for the chat WebSocket (`/ws/chat/<conversation>/?token=…`).
 * The playback engine publishes task frames per conversation; every open fake
 * socket for that conversation receives them as `message` events, exactly as
 * the real MAS socket would deliver them.
 */
type Frame = Record<string, unknown>;
type Listener = (frame: Frame) => void;

const channels = new Map<string, Set<Listener>>();

export function publishFrame(conversationId: number | null, frame: Frame): void {
  if (conversationId === null) return;
  channels.get(String(conversationId))?.forEach((listener) => listener(frame));
}

function subscribe(conversationId: string, listener: Listener): () => void {
  const set = channels.get(conversationId) ?? new Set<Listener>();
  set.add(listener);
  channels.set(conversationId, set);
  return () => set.delete(listener);
}

const CHAT_PATH = /\/ws\/chat\/([^/?#]+)/;

export function isDemoChatSocketUrl(url: string): boolean {
  return CHAT_PATH.test(url);
}

export class DemoChatSocket extends EventTarget {
  static readonly CONNECTING = 0;
  static readonly OPEN = 1;
  static readonly CLOSING = 2;
  static readonly CLOSED = 3;
  readonly CONNECTING = 0;
  readonly OPEN = 1;
  readonly CLOSING = 2;
  readonly CLOSED = 3;

  readonly url: string;
  readonly protocol = "";
  readonly extensions = "";
  binaryType: BinaryType = "blob";
  readonly bufferedAmount = 0;
  readyState = 0;

  onopen: ((event: Event) => void) | null = null;
  onmessage: ((event: MessageEvent) => void) | null = null;
  onerror: ((event: Event) => void) | null = null;
  onclose: ((event: CloseEvent | Event) => void) | null = null;

  private unsubscribe: (() => void) | null = null;

  constructor(url: string) {
    super();
    this.url = url;
    const conversationId = CHAT_PATH.exec(url)?.[1] ?? "";
    setTimeout(() => {
      if (this.readyState !== 0) return;
      this.readyState = 1;
      this.unsubscribe = subscribe(conversationId, (frame) => this.deliver(frame));
      this.fire(new Event("open"), this.onopen);
    }, 120);
  }

  send(data: string): void {
    void data; // The real chat sends nothing on the socket; tasks go through REST.
  }

  close(): void {
    if (this.readyState === 3) return;
    this.readyState = 3;
    this.unsubscribe?.();
    this.unsubscribe = null;
    const event =
      typeof CloseEvent === "function" ? new CloseEvent("close", { code: 1000 }) : new Event("close");
    this.fire(event, this.onclose);
  }

  private deliver(frame: Frame): void {
    if (this.readyState !== 1) return;
    const event = new MessageEvent("message", { data: JSON.stringify(frame) });
    this.fire(event, this.onmessage);
  }

  private fire<E extends Event>(event: E, handler: ((event: E) => void) | null): void {
    handler?.call(this, event);
    this.dispatchEvent(event);
  }
}
