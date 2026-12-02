// Tell Koach's client side of ADR 0004: send the person's Turn with `fetch` and
// read the server-sent events it answers with. `EventSource` cannot POST.
//
// A stream ends one of three ways, and callers handle each differently:
// - a `done` or `error` event: the reply is saved as done or failed;
// - `StreamDropped`: the connection ended without either, as iOS ends a
//   backgrounded Home Screen app's fetch. The reply keeps running on the
//   server and is saved, so the caller re-reads the conversation;
// - an `ApiError` before the stream starts: nothing ran, such as a reply
//   already running or no connection at all.
import { ApiError, type ErrorEnvelope } from "./api";
import type { components } from "./api.gen";

export type StreamEvent = components["schemas"]["StreamEventOut"];
export type ToolCallEvent = components["schemas"]["ToolCallEvent"];
export type OfferEvent = components["schemas"]["OfferEvent"];
export type DoneEvent = components["schemas"]["DoneEvent"];
export type ErrorEvent = components["schemas"]["ErrorEvent"];
/** What a Turn may start: the Instructions interview or drafting a skill (TDD R2 6.6). */
export type Starter = NonNullable<components["schemas"]["TurnIn"]["starter"]>;

export interface StreamHandlers {
  onStarted?: (event: components["schemas"]["StartedEvent"]) => void;
  /** A tool call has begun: its step shows live until its `tool_call` (T81). */
  onToolStart?: (event: components["schemas"]["ToolStartEvent"]) => void;
  onToolCall?: (event: ToolCallEvent) => void;
  /** A drafted write joined the Turn's offer (TDD R2 6.5). */
  onOffer?: (event: OfferEvent) => void;
  onText?: (delta: string) => void;
}

/** The connection ended before a terminal event; the reply may still be running. */
export class StreamDropped extends Error {
  constructor() {
    // Never the browser's own words: Safari reports this as a bare "Load failed".
    super("The connection dropped before the reply arrived.");
    this.name = "StreamDropped";
  }
}

/**
 * Send the person's Turn and follow Koach's reply until it ends.
 *
 * Resolves with the terminal event. Rejects with `ApiError` when the Turn was
 * refused or never reached the server, and with `StreamDropped` when the
 * stream ended early. Sending the same `id` again never runs the reply twice.
 * `photos` are up to four photos as base64, sent in the same JSON body (T81).
 * `conversation_id` is the conversation it goes in, made by its first message.
 * `starter` adds the interview's or skill drafting's paragraph to this reply.
 */
export async function sendTurn(
  turn: components["schemas"]["TurnIn"],
  handlers: StreamHandlers,
): Promise<DoneEvent | ErrorEvent> {
  let response: Response;
  try {
    response = await fetch("/api/conversation/turns", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify(turn),
      cache: "no-store",
    });
  } catch {
    throw new ApiError(0, "network_error", "The request didn't reach the server.");
  }
  if (!response.ok) throw await refusal(response);
  if (response.body === null) throw new StreamDropped();
  return readEvents(response.body, handlers);
}

async function refusal(response: Response): Promise<ApiError> {
  const requestId = response.headers.get("X-Request-ID");
  try {
    const { error } = (await response.json()) as ErrorEnvelope;
    if (typeof error?.code === "string" && typeof error.message === "string") {
      return new ApiError(response.status, error.code, error.message, error.details, requestId);
    }
  } catch {
    // Not the error envelope, such as a proxy's own page.
  }
  return new ApiError(
    response.status,
    "unexpected_response",
    "The server didn't answer as expected.",
    [],
    requestId,
  );
}

/**
 * Read server-sent events until the terminal one. Frames end at a blank line;
 * lines starting with ":" are heartbeats. Exported for tests.
 */
export async function readEvents(
  body: ReadableStream<Uint8Array>,
  handlers: StreamHandlers,
): Promise<DoneEvent | ErrorEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    for (;;) {
      let chunk: ReadableStreamReadResult<Uint8Array>;
      try {
        chunk = await reader.read();
      } catch {
        throw new StreamDropped();
      }
      if (chunk.done) break;
      // Normalised, so a frame boundary is always "\n\n" (the SSE spec allows CRLF).
      buffer += decoder.decode(chunk.value, { stream: true }).replace(/\r\n?/g, "\n");
      for (let end = buffer.indexOf("\n\n"); end !== -1; end = buffer.indexOf("\n\n")) {
        const event = parseFrame(buffer.slice(0, end));
        buffer = buffer.slice(end + 2);
        if (event === null) continue;
        if (event.type === "done" || event.type === "error") return event;
        if (event.type === "started") handlers.onStarted?.(event);
        else if (event.type === "tool_start") handlers.onToolStart?.(event);
        else if (event.type === "tool_call") handlers.onToolCall?.(event);
        else if (event.type === "offer") handlers.onOffer?.(event);
        else if (event.type === "text") handlers.onText?.(event.delta);
      }
    }
  } finally {
    reader.cancel().catch(() => {});
  }
  throw new StreamDropped();
}

function parseFrame(frame: string): StreamEvent | null {
  const data = frame
    .split("\n")
    .filter((line) => line.startsWith("data:"))
    .map((line) => line.slice(line.startsWith("data: ") ? 6 : 5))
    .join("\n");
  if (data === "") return null;
  try {
    const event = JSON.parse(data) as StreamEvent;
    return typeof event?.type === "string" ? event : null;
  } catch {
    // A frame cut short by a dropped connection; what follows decides the end.
    return null;
  }
}
