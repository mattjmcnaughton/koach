import { afterEach, describe, expect, it, vi } from "vitest";
import { StreamDropped, readEvents, sendTurn } from "./agentStream";
import { ApiError } from "./api";

const encoder = new TextEncoder();

/** A body that delivers `chunks` as given, then ends or fails with `end`. */
function body(chunks: string[], end?: Error): ReadableStream<Uint8Array> {
  let i = 0;
  return new ReadableStream({
    pull(controller) {
      if (i < chunks.length) controller.enqueue(encoder.encode(chunks[i++]));
      else if (end) controller.error(end);
      else controller.close();
    },
  });
}

const frame = (event: object) =>
  `event: ${(event as { type: string }).type}\ndata: ${JSON.stringify(event)}\n\n`;
const started = frame({ type: "started", person_turn_id: "p1", agent_turn_id: "a1" });
const tool = frame({
  type: "tool_call",
  position: 0,
  tool: "record_entry",
  status: "done",
  entry_id: "e1",
});
const done = frame({ type: "done", turn_id: "a1", text: "Recorded 8,200 steps." });

function recorder() {
  const seen: string[] = [];
  return {
    seen,
    handlers: {
      onStarted: (e: { agent_turn_id: string }) => seen.push(`started ${e.agent_turn_id}`),
      onToolCall: (e: { tool: string; entry_id: string | null }) =>
        seen.push(`tool ${e.tool} ${e.entry_id}`),
      onText: (delta: string) => seen.push(`text ${delta}`),
    },
  };
}

describe("readEvents", () => {
  it("hands an offer event to onOffer with its lines, between the calls and the words", async () => {
    const seen: string[] = [];
    const offer = frame({
      type: "offer",
      offer_id: "o1",
      lines: [{ position: 1, line: "Rest day tomorrow" }],
    });
    await readEvents(body([started, tool, offer, frame({ type: "text", delta: "Ok." }), done]), {
      onToolCall: (e) => seen.push(`tool ${e.tool}`),
      onOffer: (e) => seen.push(`offer ${e.offer_id} ${e.lines.map((l) => l.line).join()}`),
      onText: (delta) => seen.push(`text ${delta}`),
    });
    expect(seen).toEqual(["tool record_entry", "offer o1 Rest day tomorrow", "text Ok."]);
  });

  it("hands each event over in order and returns the terminal one", async () => {
    const { seen, handlers } = recorder();
    const text = (delta: string) => frame({ type: "text", delta });
    const end = await readEvents(
      body([started, tool, text("Recorded "), text("8,200 steps."), done]),
      handlers,
    );
    expect(seen).toEqual([
      "started a1",
      "tool record_entry e1",
      "text Recorded ",
      "text 8,200 steps.",
    ]);
    expect(end).toEqual({ type: "done", turn_id: "a1", text: "Recorded 8,200 steps." });
  });

  it("joins frames split across chunks, mid-line and mid-character, and skips heartbeats", async () => {
    const { seen, handlers } = recorder();
    const whole = `${started}: heartbeat\n\n${frame({ type: "text", delta: "Café ≈ 2 km" })}${done}`;
    // Split inside the multi-byte "é" as well as inside lines and at "\n|\n".
    const bytes = encoder.encode(whole);
    const cuts = [7, 40, 41, bytes.indexOf(0xc3) + 1, bytes.length - 3];
    const pieces: Uint8Array[] = [];
    let at = 0;
    for (const cut of cuts) {
      pieces.push(bytes.slice(at, cut));
      at = cut;
    }
    pieces.push(bytes.slice(at));
    let i = 0;
    const stream = new ReadableStream<Uint8Array>({
      pull(controller) {
        if (i < pieces.length) controller.enqueue(pieces[i++]);
        else controller.close();
      },
    });
    const end = await readEvents(stream, handlers);
    expect(seen).toEqual(["started a1", "text Café ≈ 2 km"]);
    expect(end.type).toBe("done");
  });

  it("reads CRLF frames", async () => {
    const { seen, handlers } = recorder();
    const end = await readEvents(body([started.replace(/\n/g, "\r\n"), done]), handlers);
    expect(seen).toEqual(["started a1"]);
    expect(end.type).toBe("done");
  });

  it("returns an error event as the end, not as a throw", async () => {
    const error = { type: "error", code: "reply_failed", message: "Koach couldn't finish." };
    const end = await readEvents(body([started, frame(error)]), {});
    expect(end).toEqual(error);
  });

  it("stops at the terminal event and ignores anything after it", async () => {
    const { seen, handlers } = recorder();
    await readEvents(body([done, tool]), handlers);
    expect(seen).toEqual([]);
  });

  it("is a dropped stream when the body ends before a terminal event", async () => {
    const { seen, handlers } = recorder();
    await expect(
      readEvents(body([started, frame({ type: "text", delta: "Recor" })]), handlers),
    ).rejects.toBeInstanceOf(StreamDropped);
    // What arrived before the drop was still handed over.
    expect(seen).toEqual(["started a1", "text Recor"]);
  });

  it("is a dropped stream, not Safari's 'Load failed', when the read fails", async () => {
    const dropped = readEvents(body([started], new TypeError("Load failed")), {});
    await expect(dropped).rejects.toBeInstanceOf(StreamDropped);
    await expect(dropped).rejects.not.toThrow("Load failed");
  });

  it("is a dropped stream when the last frame is cut short", async () => {
    await expect(readEvents(body([started, 'data: {"type":"do']), {})).rejects.toBeInstanceOf(
      StreamDropped,
    );
  });
});

describe("sendTurn", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("posts the Turn as JSON and follows the stream", async () => {
    const fetch = vi.fn(async () => new Response(body([started, done]), { status: 200 }));
    vi.stubGlobal("fetch", fetch);
    const end = await sendTurn({ id: "p1", text: "8200 steps" }, {});
    expect(end.type).toBe("done");
    expect(fetch).toHaveBeenCalledWith(
      "/api/conversation/turns",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ id: "p1", text: "8200 steps" }),
      }),
    );
  });

  it("is an ApiError with the server's code when the Turn is refused before streaming", async () => {
    const envelope = {
      error: { code: "reply_running", message: "Koach is still answering.", details: [] },
    };
    vi.stubGlobal("fetch", async () => Response.json(envelope, { status: 409 }));
    const refused = sendTurn({ id: "p1", text: "hi" }, {});
    await expect(refused).rejects.toBeInstanceOf(ApiError);
    await expect(refused).rejects.toMatchObject({ status: 409, code: "reply_running" });
  });

  it("is a network_error ApiError when the request never reaches the server", async () => {
    vi.stubGlobal("fetch", async () => {
      throw new TypeError("Load failed");
    });
    await expect(sendTurn({ id: "p1", text: "hi" }, {})).rejects.toMatchObject({
      status: 0,
      code: "network_error",
    });
  });
});
