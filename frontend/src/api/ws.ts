// Thin WebSocket client for the runtime channel (contract §9).
// Read-only: it never sends writes (those go through the REST write endpoint).

export interface TagValue {
  value: number | boolean | string | null;
  quality: "good" | "bad" | "uncertain";
  ts: number;
}

export interface ScadaSocketHandlers {
  onValue: (tagId: string, value: TagValue) => void;
  onConnection?: (connectionId: string, state: string) => void;
  onStatusChange?: (status: "connecting" | "open" | "closed") => void;
}

export class ScadaSocket {
  private ws: WebSocket | null = null;
  private closedByUser = false;
  private reconnectTimer: number | null = null;

  constructor(
    private readonly url: string,
    private readonly tagIds: string[],
    private readonly handlers: ScadaSocketHandlers,
  ) {}

  connect(): void {
    this.handlers.onStatusChange?.("connecting");
    const ws = new WebSocket(this.url);
    this.ws = ws;

    ws.onopen = () => {
      this.handlers.onStatusChange?.("open");
      // Subscribe (server replies with a snapshot, then live updates).
      ws.send(JSON.stringify({ op: "subscribe", channel: "tags", tag_ids: this.tagIds }));
      ws.send(JSON.stringify({ op: "subscribe", channel: "connections" }));
    };

    ws.onmessage = (event: MessageEvent<string>) => {
      const msg = JSON.parse(event.data) as Record<string, unknown>;
      switch (msg.type) {
        case "value":
          this.handlers.onValue(msg.tag_id as string, {
            value: msg.value as TagValue["value"],
            quality: msg.quality as TagValue["quality"],
            ts: msg.ts as number,
          });
          break;
        case "snapshot":
          if (msg.channel === "tags") {
            for (const item of msg.items as Array<Record<string, unknown>>) {
              this.handlers.onValue(item.tag_id as string, {
                value: item.value as TagValue["value"],
                quality: item.quality as TagValue["quality"],
                ts: item.ts as number,
              });
            }
          }
          break;
        case "connection":
          this.handlers.onConnection?.(msg.connection_id as string, msg.state as string);
          break;
        default:
          break;
      }
    };

    ws.onclose = () => {
      this.handlers.onStatusChange?.("closed");
      if (!this.closedByUser) {
        // Reconnect with a short backoff and re-subscribe (handled in onopen).
        this.reconnectTimer = window.setTimeout(() => this.connect(), 2000);
      }
    };
  }

  close(): void {
    this.closedByUser = true;
    if (this.reconnectTimer) window.clearTimeout(this.reconnectTimer);
    this.ws?.close();
  }
}
