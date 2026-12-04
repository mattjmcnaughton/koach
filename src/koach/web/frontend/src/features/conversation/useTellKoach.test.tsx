import { readMealPhoto } from "@/lib/mealPhoto";
import { QueryClient, QueryClientProvider, onlineManager } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Turn } from "./conversation";
import { NOT_FINISHED, NOT_REACHED, useConversation, useTellKoach } from "./useTellKoach";

// jsdom draws no images: a chosen photo reads as fixed base64, with a preview
// URL of its own; `dropped` lists the URLs let go.
const { dropped } = vi.hoisted(() => ({ dropped: [] as string[] }));
vi.mock("@/lib/mealPhoto", () => {
  let read = 0;
  return {
    readMealPhoto: vi.fn(async () => ({ base64: "cGhvdG8=", previewUrl: `blob:meal-${++read}` })),
    dropPhoto: (photo: { previewUrl: string }) => dropped.push(photo.previewUrl),
    previewOf: () => `blob:file-${++read}`,
    dropPreview: () => {},
  };
});

// The send and recovery paths of Tell Koach against a stubbed server: what the
// person sees, which Turn ID each send carries, and that typed words survive.

const frame = (event: object) =>
  `event: ${(event as { type: string }).type}\ndata: ${JSON.stringify(event)}\n\n`;

function stream(text: string): Response {
  return new Response(text, {
    status: 200,
    headers: { "Content-Type": "text/event-stream" },
  });
}

function turn(id: string, author: Turn["author"], status: Turn["status"], reply_to: string | null) {
  return {
    id,
    author,
    status,
    reply_to,
    agent_id: author === "agent" ? "koach" : null,
    agent_name: author === "agent" ? "Koach" : null,
    text: author === "agent" ? "Saved." : "hi",
    photo_count: 0,
    started_at: "2026-11-29T12:00:00Z",
    tool_calls: [],
  };
}

const conversation = (turns: object[]) =>
  Response.json({
    id: "c1",
    title: "Koach",
    started_by: "person",
    archived: false,
    turns,
    agent_mode: "apply_directly",
  });

const refusal = (status: number, code: string, message: string) =>
  Response.json({ error: { code, message, details: [] } }, { status });

/** Answers each request with the next handler for its method; records the Turn IDs sent. */
function server(
  posts: ((id: string) => Response | Promise<Response>)[],
  gets: ((id: string) => Response)[] = [],
) {
  const sent: string[] = [];
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    if (init?.method === "POST") {
      const { id } = JSON.parse(String(init.body));
      sent.push(id);
      const next = posts.shift();
      if (!next) throw new Error("no POST expected");
      return next(id);
    }
    expect(url).toMatch(/^\/api\/conversations\//);
    const next = gets.length > 1 ? gets.shift() : gets[0];
    if (!next) throw new Error("no GET expected");
    return next(sent[sent.length - 1]);
  });
  return sent;
}

function setup() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  return renderHook(() => useTellKoach(), { wrapper });
}

const offline = () => {
  throw new TypeError("Load failed");
};

afterEach(() => vi.unstubAllGlobals());

describe("useTellKoach", () => {
  it("recovers a dropped stream by reading the saved reply, without sending again", async () => {
    const sent = server(
      [(id) => stream(frame({ type: "started", person_turn_id: id, agent_turn_id: "a1" }))],
      [(id) => conversation([turn(id, "person", "done", null), turn("a1", "agent", "done", id)])],
    );
    const { result } = setup();
    await act(() => result.current.send("8200 steps"));
    expect(result.current.failure).toBeNull();
    expect(result.current.draft).toBe("");
    expect(sent).toHaveLength(1);
  });

  it("keeps the words after a failure, and sending them again reuses the Turn's ID", async () => {
    const sent = server(
      [offline, () => stream(frame({ type: "done", turn_id: "a1", text: "Saved." }))],
      // The one look after the failed fetch finds nothing: it never arrived.
      [() => conversation([])],
    );
    const { result } = setup();
    await act(() => result.current.send("Two eggs"));
    expect(result.current.failure?.message).toBe(NOT_REACHED);
    expect(result.current.draft).toBe("Two eggs");
    await act(() => result.current.send("Two eggs"));
    expect(result.current.failure).toBeNull();
    expect(sent[1]).toBe(sent[0]);
  });

  it("says a send made offline never reached Koach, instead of waiting to be online", async () => {
    // The phone's offline event pauses React Query's own fetches; the look after
    // a failed send must still be made, and its failure end the wait.
    server([offline], [offline]);
    onlineManager.setOnline(false);
    try {
      const { result } = setup();
      await act(() => result.current.send("Two eggs"));
      expect(result.current.failure?.message).toBe(NOT_REACHED);
      expect(result.current.draft).toBe("Two eggs");
    } finally {
      onlineManager.setOnline(true);
    }
  });

  it("sends other words as a new Turn after a failure", async () => {
    const sent = server(
      [offline, () => stream(frame({ type: "done", turn_id: "a1", text: "Saved." }))],
      [() => conversation([])],
    );
    const { result } = setup();
    await act(() => result.current.send("Two eggs"));
    await act(() => result.current.send("Three eggs"));
    expect(sent[1]).not.toBe(sent[0]);
  });

  it("follows a resend refused as still running until its reply is saved", async () => {
    const sent = server(
      [offline, () => refusal(409, "reply_running", "Koach is still answering.")],
      [
        () => conversation([]),
        (id) => conversation([turn(id, "person", "done", null), turn("a1", "agent", "done", id)]),
      ],
    );
    const { result } = setup();
    await act(() => result.current.send("Slept 7 h"));
    await act(() => result.current.send("Slept 7 h"));
    expect(result.current.failure).toBeNull();
    expect(sent).toHaveLength(2);
  });

  it.each([
    [409, "reply_running", "Koach is still answering. Wait for that reply first."],
    [409, "model_key_required", "Add your OpenRouter key in You to use Koach."],
    [503, "agent_busy", "Koach is busy right now. Send it again in a moment."],
  ])(
    "shows a %i %s refusal in the server's words and keeps the text",
    async (status, code, message) => {
      server([() => refusal(status, code, message)]);
      const { result } = setup();
      await act(() => result.current.send("lunch"));
      expect(result.current.failure?.message).toBe(message);
      expect(result.current.draft).toBe("lunch");
    },
  );

  it("says the reply failed when the saved reply failed", async () => {
    server(
      [(id) => stream(frame({ type: "started", person_turn_id: id, agent_turn_id: "a1" }))],
      [(id) => conversation([turn(id, "person", "done", null), turn("a1", "agent", "failed", id)])],
    );
    const { result } = setup();
    await act(() => result.current.send("lunch"));
    expect(result.current.failure?.message).toBe(NOT_FINISHED);
  });

  it("never overwrites words typed while the reply was on its way", async () => {
    let refuse: (r: Response) => void = () => {};
    server([
      () =>
        new Promise<Response>((resolve) => {
          refuse = resolve;
        }),
    ]);
    const { result } = setup();
    const sending = result.current.send("Two eggs");
    await waitFor(() => expect(result.current.pending).not.toBeNull());
    act(() => result.current.setDraft("and coffee"));
    refuse(refusal(503, "agent_busy", "Koach is busy right now."));
    await act(() => sending);
    expect(result.current.draft).toBe("and coffee");
    expect(result.current.failure?.text).toBe("Two eggs");
  });

  it("once the Turn has been seen, a later failed read keeps waiting instead of saying it never arrived", async () => {
    let reads = 0;
    server(
      [offline],
      [
        (id) => {
          reads += 1;
          if (reads === 2) offline();
          const reply = turn("a1", "agent", reads === 1 ? "running" : "done", id);
          return conversation([turn(id, "person", "done", null), reply]);
        },
      ],
    );
    const { result } = setup();
    await act(() => result.current.send("Slept 7 h"));
    expect(result.current.failure).toBeNull();
    expect(reads).toBe(3);
  }, 10_000);

  it("takes the next send as soon as a reply ends, while the conversation is still re-read", async () => {
    // The first read answers; every re-read after it hangs, as on a slow phone.
    let reads = 0;
    const posts: string[] = [];
    vi.stubGlobal("fetch", async (_url: string, init?: RequestInit) => {
      if (init?.method === "POST") {
        const { id } = JSON.parse(String(init.body));
        posts.push(id);
        return stream(
          frame({ type: "started", person_turn_id: id, agent_turn_id: `a${posts.length}` }) +
            frame({ type: "done", turn_id: `a${posts.length}`, text: "Saved." }),
        );
      }
      reads += 1;
      return reads === 1 ? conversation([]) : new Promise<Response>(() => {});
    });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    );
    const { result } = renderHook(
      () => {
        const tell = useTellKoach();
        return {
          tell,
          conversation: useConversation(tell.chat.fresh ? null : tell.chat.id, false),
        };
      },
      { wrapper },
    );
    // An existing chat, so its Turns are read once before the send.
    act(() => void result.current.tell.switchTo("c1"));
    await waitFor(() => expect(result.current.conversation.data).toBeDefined());
    act(() => {
      void result.current.tell.send("8200 steps");
    });
    await waitFor(() => expect(result.current.tell.pending).toBeNull());
    expect(reads).toBe(2);
    // The finished Turns show from what streamed, before the re-read returns.
    expect(result.current.conversation.data?.turns.map((t) => t.status)).toEqual(["done", "done"]);
    act(() => {
      void result.current.tell.send("and coffee");
    });
    await waitFor(() => expect(posts).toHaveLength(2));
  });
});

describe("offers", () => {
  it("keeps a finished reply's drafted offer, with every call's lines, until the re-read", async () => {
    let reads = 0;
    vi.stubGlobal("fetch", async (_url: string, init?: RequestInit) => {
      if (init?.method === "POST") {
        const { id } = JSON.parse(String(init.body));
        const offer = (position: number, line: string) =>
          frame({ type: "offer", offer_id: "o1", lines: [{ position, line }] });
        return stream(
          frame({ type: "started", person_turn_id: id, agent_turn_id: "a1" }) +
            offer(1, "Rest day tomorrow") +
            offer(2, "Rest day on Thu 3 Dec") +
            frame({ type: "done", turn_id: "a1", text: "Here's what I'd plan.", offer_id: "o1" }),
        );
      }
      reads += 1;
      // The re-read after the reply hangs, as on a slow phone.
      return reads === 1 ? conversation([]) : new Promise<Response>(() => {});
    });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    );
    const { result } = renderHook(
      () => {
        const tell = useTellKoach();
        return {
          tell,
          conversation: useConversation(tell.chat.fresh ? null : tell.chat.id, false),
        };
      },
      { wrapper },
    );
    // An existing chat, so its Turns are read once before the send.
    act(() => void result.current.tell.switchTo("c1"));
    await waitFor(() => expect(result.current.conversation.data).toBeDefined());
    act(() => {
      void result.current.tell.send("rest this week");
    });
    await waitFor(() => expect(result.current.tell.pending).toBeNull());
    const reply = result.current.conversation.data?.turns.find((t) => t.id === "a1");
    expect(reply?.offer?.status).toBe("drafting");
    expect(reply?.offer?.lines.map((l) => l.line)).toEqual([
      "Rest day tomorrow",
      "Rest day on Thu 3 Dec",
    ]);
  });
});

describe("photos", () => {
  const question = {
    type: "tool_call",
    position: 0,
    tool: "ask_clarifying_question",
    status: "done",
    entry_id: null,
    question: "About a cup of rice, or more?",
    options: ["About a cup", "Two cups"],
  };

  /** Each POST's body, answered by the next reply in turn. */
  function photoServer(replies: ((id: string) => string)[]) {
    const bodies: { id: string; text: string; photos?: string[] }[] = [];
    vi.stubGlobal("fetch", async (_url: string, init?: RequestInit) => {
      if (init?.method !== "POST") return conversation([]);
      const body = JSON.parse(String(init.body));
      bodies.push(body);
      const next = replies.shift();
      if (!next) throw new Error("no POST expected");
      return stream(next(body.id));
    });
    return bodies;
  }
  const started = (id: string, agent: string) =>
    frame({ type: "started", person_turn_id: id, agent_turn_id: agent });

  it("keeps the attached photos' previews when another is added or one removed", async () => {
    photoServer([]);
    const { result } = setup();
    const file = () => new File(["x"], "meal.jpg", { type: "image/jpeg" });
    await act(() => result.current.attach([file()]));
    await act(() => result.current.attach([file(), file()]));
    const [first, second, third] = result.current.photos;
    expect(dropped).not.toContain(first.previewUrl);
    act(() => result.current.removePhoto(second));
    expect(result.current.photos).toEqual([first, third]);
    expect(dropped).toContain(second.previewUrl);
    expect(dropped).not.toContain(first.previewUrl);
    expect(dropped).not.toContain(third.previewUrl);
  });

  it("sends the photo again with the answer to a question, then lets it go", async () => {
    const bodies = photoServer([
      (id) =>
        started(id, "a1") + frame(question) + frame({ type: "done", turn_id: "a1", text: "" }),
      (id) => started(id, "a2") + frame({ type: "done", turn_id: "a2", text: "Recorded." }),
    ]);
    const { result } = setup();
    await act(() => result.current.attach([new File(["x"], "meal.jpg", { type: "image/jpeg" })]));
    await act(() => result.current.send(""));
    expect(bodies[0]).toMatchObject({ text: "", photos: ["cGhvdG8="] });
    // Asked: the photo stays for the answer.
    expect(result.current.photos).toHaveLength(1);

    await act(() => result.current.send("About a cup"));
    expect(bodies[1]).toMatchObject({ text: "About a cup", photos: ["cGhvdG8="] });
    expect(bodies[1].id).not.toBe(bodies[0].id);
    // Recorded: nothing keeps the photo any more.
    expect(result.current.photos).toHaveLength(0);
  });

  it("sends nothing while a chosen photo is still being read, so it never leaves without it", async () => {
    const bodies = photoServer([
      (id) => started(id, "a1") + frame({ type: "done", turn_id: "a1", text: "Recorded." }),
    ]);
    let finish = () => {};
    vi.mocked(readMealPhoto).mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finish = () => resolve({ base64: "cGhvdG8=", previewUrl: "blob:slow" });
        }),
    );
    const { result } = setup();
    let attaching = Promise.resolve();
    act(() => {
      attaching = result.current.attach([new File(["x"], "meal.jpg", { type: "image/jpeg" })]);
    });
    // Shown at once, before it is read; Send waits.
    expect(result.current.reading).toHaveLength(1);
    await act(() => result.current.send("lunch"));
    expect(bodies).toHaveLength(0);

    await act(async () => {
      finish();
      await attaching;
    });
    expect(result.current.reading).toHaveLength(0);
    await act(() => result.current.send("lunch"));
    expect(bodies[0]).toMatchObject({ text: "lunch", photos: ["cGhvdG8="] });
  });

  it("keeps a photo removed while it was being read gone once the read ends", async () => {
    photoServer([]);
    let finish = () => {};
    vi.mocked(readMealPhoto).mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finish = () => resolve({ base64: "cGhvdG8=", previewUrl: "blob:late" });
        }),
    );
    const { result } = setup();
    let attaching = Promise.resolve();
    act(() => {
      attaching = result.current.attach([new File(["x"], "meal.jpg", { type: "image/jpeg" })]);
    });
    // Closing Koach removes every photo, the one still being read too.
    act(() => result.current.removePhoto());
    expect(result.current.reading).toHaveLength(0);
    await act(async () => {
      finish();
      await attaching;
    });
    expect(result.current.photos).toHaveLength(0);
    expect(dropped).toContain("blob:late");
  });

  it("sends a failed photo Turn again with its ID and photo; removing the photo drops it", async () => {
    const failed = (agent: string) => (id: string) =>
      started(id, agent) +
      frame({ type: "error", code: "reply_failed", message: "Koach couldn't finish that reply." });
    const bodies = photoServer([failed("a1"), failed("a2")]);
    const { result } = setup();
    await act(() => result.current.attach([new File(["x"], "meal.jpg", { type: "image/jpeg" })]));
    await act(() => result.current.send(""));
    expect(result.current.failure).toMatchObject({ text: "" });
    // Send again, as the banner does: the same Turn, with its photo.
    await act(() => result.current.send(result.current.failure?.text ?? ""));
    expect(bodies[1]).toEqual(bodies[0]);
    expect(bodies[1].photos).toEqual(["cGhvdG8="]);

    // Removing the photo, as closing the sheet does, leaves no Send again that does nothing.
    act(() => result.current.removePhoto());
    expect(result.current.failure).toBeNull();
    expect(result.current.photos).toHaveLength(0);
  });

  it("drops the photo after a reply that does not ask, and sends none next", async () => {
    const bodies = photoServer([
      (id) => started(id, "a1") + frame({ type: "done", turn_id: "a1", text: "Recorded." }),
      (id) => started(id, "a2") + frame({ type: "done", turn_id: "a2", text: "Noted." }),
    ]);
    const { result } = setup();
    await act(() => result.current.attach([new File(["x"], "meal.jpg", { type: "image/jpeg" })]));
    await act(() => result.current.send("lunch"));
    expect(result.current.photos).toHaveLength(0);
    await act(() => result.current.send("and a coffee"));
    expect(bodies[1].photos).toBeUndefined();
  });
});

describe("starters", () => {
  /** A server whose replies end when the test says, recording each Turn's starter. */
  function held() {
    const starters: (string | undefined)[] = [];
    const ends: ((frames: string) => void)[] = [];
    vi.stubGlobal("fetch", async (_url: string, init?: RequestInit) => {
      if (init?.method !== "POST") return conversation([]);
      const body = JSON.parse(String(init.body));
      starters.push(body.starter);
      const n = starters.length;
      const started = frame({ type: "started", person_turn_id: body.id, agent_turn_id: `a${n}` });
      return new Promise<Response>((resolve) => {
        ends.push((frames) =>
          resolve(stream(started + frames + frame({ type: "done", turn_id: `a${n}`, text: "" }))),
        );
      });
    });
    const call = (offer: string | null) =>
      frame({
        type: "tool_call",
        position: 0,
        tool: offer ? "edit_instructions" : "read_instructions",
        status: "done",
        entry_id: null,
        offer_id: offer,
      });
    return { starters, end: (n: number, offer: string | null) => ends[n](call(offer)) };
  }

  it("carries the starter with each answer until a reply offers the draft", async () => {
    const server = held();
    const { result } = setup();
    act(() => result.current.begin("interview_instructions", "Interview me"));
    await waitFor(() => expect(server.starters).toHaveLength(1));
    server.end(0, null);
    await waitFor(() => expect(result.current.pending).toBeNull());
    expect(result.current.starter).toBe("interview_instructions");

    act(() => void result.current.send("Short replies"));
    await waitFor(() => expect(server.starters).toHaveLength(2));
    server.end(1, "o1");
    await waitFor(() => expect(result.current.starter).toBeNull());
    expect(server.starters).toEqual(["interview_instructions", "interview_instructions"]);
  });

  it("stays ended when End is tapped while a reply runs", async () => {
    const server = held();
    const { result } = setup();
    act(() => result.current.begin("draft_skill", "Help me draft a new skill."));
    await waitFor(() => expect(server.starters).toHaveLength(1));
    act(() => result.current.endStarter());
    server.end(0, null);
    await waitFor(() => expect(result.current.pending).toBeNull());
    expect(result.current.starter).toBeNull();

    act(() => void result.current.send("I ate oats"));
    await waitFor(() => expect(server.starters).toHaveLength(2));
    expect(server.starters[1]).toBeUndefined();
    server.end(1, null);
    await waitFor(() => expect(result.current.pending).toBeNull());
  });
});
