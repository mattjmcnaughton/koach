import { type Starter, StreamDropped, type ToolCallEvent, sendTurn } from "@/lib/agentStream";
import { ApiError, apiFetch } from "@/lib/api";
import { type MealPhoto, dropPhoto, dropPreview, previewOf, readMealPhoto } from "@/lib/mealPhoto";
import { type QueryClient, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  AGENT_ID,
  AGENT_NAME,
  type Conversation,
  MAX_PHOTOS,
  type Turn,
  asksQuestion,
  conversationKey,
  conversationsKey,
  replyTo,
} from "./conversation";
import { type DraftedLines, addDrafted, draftingOffer } from "./offers/offers";

/** The person's Turn while its reply is on its way, and what has streamed of it. */
export interface Pending {
  id: string;
  /** The conversation it was sent into: switching away waits for it (T81). */
  conversationId: string;
  text: string;
  photos: number;
  agentTurnId: string | null;
  calls: ToolCallEvent[];
  /** The tool step running now, shown live until its call is saved (T81). */
  step: string | null;
  /** What the reply has drafted into its offer so far, shown as it streams. */
  drafted: DraftedLines | null;
  reply: string;
  /** `recovering`: the stream dropped and the saved Turn is being re-read. */
  phase: "sending" | "streaming" | "recovering";
}

/** A send that did not end in a reply. Its ID is reused, so sending again runs nothing twice. */
export interface Failure {
  id: string;
  text: string;
  /** The photos it was sent with: the same words and photos are the same Turn. */
  photos: MealPhoto[];
  message: string;
}

/**
 * The conversation the composer sends into. `fresh` is a new chat with an ID
 * chosen here: the server makes it with its first message, so an empty chat is
 * never stored (ADR 0017).
 */
export interface Chat {
  id: string;
  fresh: boolean;
}

export const NOT_REACHED = `That didn't reach ${AGENT_NAME}. What you typed is still here.`;
export const NOT_FINISHED = `${AGENT_NAME} couldn't finish that reply. Send it again.`;
// A reply still running this long after the drop reads as failed on the
// server (STALE_AFTER, TDD 5.7), so the client stops waiting then too.
const RECOVER_FOR_MS = 150_000;
const RECOVER_EVERY_MS = 1_500;

/** Waits `ms`, or less when the page comes back into view, as a Home Screen app does. */
function pause(ms: number): Promise<void> {
  return new Promise((resolve) => {
    const done = () => {
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisible);
      resolve();
    };
    const onVisible = () => {
      if (document.visibilityState === "visible") done();
    };
    const timer = setTimeout(done, ms);
    document.addEventListener("visibilitychange", onVisible);
  });
}

/** One conversation; a chat the server has not made yet reads as empty. */
async function readConversation(id: string): Promise<Conversation | null> {
  try {
    return await apiFetch("/api/conversations/{conversation_id}", {
      params: { conversation_id: id },
    });
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
}

type Outcome = "done" | "failed" | "not_reached";

/**
 * Re-read the conversation until the Turn's reply is saved as done or failed.
 * The reply runs on the server whatever happens to the stream (ADR 0004), so
 * this finds what it recorded instead of sending again.
 *
 * Until the Turn has been seen, a read that fails ends the wait when
 * `sentForSure` is false: the request may never have left the phone.
 *
 * Each look is a read of its own, started after the send, then cached. Through
 * React Query it could join a read begun before the send, or wait without
 * reading at all while the browser says it is offline.
 */
async function recover(
  queryClient: QueryClient,
  conversationId: string,
  id: string,
  sentForSure: boolean,
): Promise<Outcome> {
  const until = Date.now() + RECOVER_FOR_MS;
  let seen = sentForSure;
  for (;;) {
    try {
      const data = await readConversation(conversationId);
      if (data) queryClient.setQueryData(conversationKey(conversationId), data);
      if (!data?.turns.some((t) => t.id === id)) return "not_reached";
      seen = true;
      const reply = replyTo(data.turns, id);
      if (reply?.status === "done") return "done";
      if (reply?.status === "failed") return "failed";
    } catch {
      if (!seen) return "not_reached";
      // Still offline: keep trying until the reply would read as failed anyway.
    }
    if (Date.now() >= until) return "failed";
    await pause(RECOVER_EVERY_MS);
  }
}

/**
 * What a send that threw means: a refusal the server explained before
 * streaming, or a Turn whose reply may be running, to recover by reading.
 */
function classify(
  error: unknown,
  resend: boolean,
): { refused: string } | { recover: { sentForSure: boolean } } {
  if (error instanceof StreamDropped) return { recover: { sentForSure: true } };
  if (error instanceof ApiError && error.code === "reply_running" && resend)
    return { recover: { sentForSure: true } };
  if (error instanceof ApiError && error.status !== 0 && error.code !== "unexpected_response")
    return { refused: error.message };
  // A fetch that failed outright may still have reached the server, as iOS
  // fails a backgrounded app's request with "Load failed".
  return { recover: { sentForSure: false } };
}

const OUTCOME_MESSAGE: Record<Outcome, string | null> = {
  done: null,
  failed: NOT_FINISHED,
  not_reached: NOT_REACHED,
};

/**
 * Put a finished reply in the cached conversation as it streamed, so the
 * composer frees at once and the Turn never blinks out before the re-read.
 */
function remember(
  queryClient: QueryClient,
  streamed: {
    id: string;
    conversationId: string;
    text: string;
    photos: number;
    agentTurnId: string | null;
    calls: ToolCallEvent[];
    drafted: DraftedLines | null;
  },
  end: { type: "done"; text: string } | { type: "error" },
) {
  const { id, conversationId, text, photos, agentTurnId, calls, drafted } = streamed;
  if (agentTurnId === null) return;
  queryClient.setQueryData<Conversation | null>(conversationKey(conversationId), (data) => {
    if (data?.turns.some((t) => t.id === agentTurnId)) return data;
    const now = new Date().toISOString();
    const person: Turn = {
      id,
      author: "person",
      agent_id: null,
      agent_name: null,
      reply_to: null,
      text: text || null,
      photo_count: photos,
      kind: "reply",
      status: "done",
      started_at: now,
      tool_calls: [],
    };
    const agent: Turn = {
      id: agentTurnId,
      author: "agent",
      agent_id: AGENT_ID,
      agent_name: AGENT_NAME,
      reply_to: id,
      text: end.type === "done" ? end.text : null,
      photo_count: 0,
      kind: "reply",
      status: end.type === "done" ? "done" : "failed",
      started_at: now,
      tool_calls: calls.map(({ type: _, ...call }) => call),
      // Its offer stays on screen as drafted until the re-read shows it open.
      offer: end.type === "done" && drafted ? draftingOffer(drafted, agentTurnId, AGENT_ID) : null,
    };
    const turns = data?.turns ?? [];
    const known = turns.some((t) => t.id === id);
    const base: Conversation = data ?? {
      id: conversationId,
      title: text || "New conversation",
      started_by: "person",
      archived: false,
      agent_mode: "apply_directly",
      turns: [],
    };
    return { ...base, turns: [...turns, ...(known ? [] : [person]), agent] };
  });
}

/** A conversation, re-read every few seconds while a reply runs that this page isn't following. */
export function useConversation(id: string | null, following: boolean) {
  return useQuery({
    queryKey: conversationKey(id ?? "none"),
    queryFn: () => readConversation(id ?? ""),
    enabled: id !== null,
    refetchInterval: (query) =>
      !following && query.state.data?.turns.some((t) => t.status === "running") ? 2_000 : false,
  });
}

/** The list, with the 2-hour rule's answer and the open offers count. */
export function useConversations(openOffersOnly = false) {
  return useQuery({
    queryKey: [...conversationsKey, openOffersOnly ? "offers" : "all"],
    queryFn: () =>
      apiFetch("/api/conversations", {
        query: openOffersOnly ? { open_offers: "true" } : undefined,
      }),
  });
}

const newChat = (): Chat => ({ id: crypto.randomUUID(), fresh: true });

/**
 * Tell Koach: the conversation being written in, the draft, up to four photos,
 * the Turn on its way, and the last send that failed. It lives above the
 * sheet, so closing the sheet keeps the draft and lets a reply finish; closing
 * drops the photos (constitution 5.3).
 *
 * The server never keeps a photo, so the photos stay here until a reply that
 * did not end in a clarifying question is done: an answer to the question is
 * sent with them again, and the agent carries on with the same photos (TDD 8).
 *
 * One reply runs at a time: while one streams, the chat cannot change (T81).
 */
export function useTellKoach() {
  const queryClient = useQueryClient();
  const [chat, setChat] = useState<Chat>(newChat);
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState<Pending | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [photos, setPhotos] = useState<MealPhoto[]>([]);
  const [photoError, setPhotoError] = useState<string | null>(null);
  // The photos went with a Turn that asked a question, and go again with the answer.
  const [carried, setCarried] = useState(false);
  // Photos chosen but still being read, shown from the files as chosen: reading
  // and shrinking one can take seconds on a busy device, and a send waits for
  // them, or they would miss it.
  const [reading, setReading] = useState<string[]>([]);
  // Bumped when every photo is removed, so a read still running is let go.
  const removals = useRef(0);
  // The interview or skill drafting under way: each answer carries it until a
  // reply offers the draft, or the person ends it (TDD R2 6.6).
  const [starter, setStarter] = useState<Starter | null>(null);
  const busy = useRef(false);

  /** Attach photos the person took or chose, up to four in all. */
  const attach = useCallback(
    async (files: File[]) => {
      setPhotoError(null);
      const previews = files.map(previewOf);
      setReading((now) => [...now, ...previews]);
      const removed = removals.current;
      try {
        const read = await Promise.all(files.map((file) => readMealPhoto(file)));
        // Removed while being read, such as by closing Koach: it stays gone.
        if (removals.current !== removed) {
          for (const p of read) dropPhoto(p);
          return;
        }
        setPhotos((now) => {
          const kept = [...now, ...read].slice(0, MAX_PHOTOS);
          for (const extra of read.filter((p) => !kept.includes(p))) dropPhoto(extra);
          return kept;
        });
        if (files.length + photos.length > MAX_PHOTOS)
          setPhotoError(`Up to ${MAX_PHOTOS} photos go with one message.`);
        setCarried(false);
      } catch {
        setPhotoError("That photo couldn't be read. Try another photo.");
      } finally {
        setReading((now) => now.filter((url) => !previews.includes(url)));
        for (const url of previews) dropPreview(url);
      }
    },
    [photos.length],
  );

  const settle = useCallback(async () => {
    // Whatever the reply recorded or changed shows everywhere at once.
    await Promise.all(
      [
        ["conversation"],
        conversationsKey,
        ["entries"],
        ["season"],
        ["profile"],
        ["usual-meals"],
        ["skills"],
        ["offers"],
      ].map((queryKey) => queryClient.invalidateQueries({ queryKey })),
    );
  }, [queryClient]);

  const send = useCallback(
    async (typed: string, starting?: Starter) => {
      const text = typed.trim();
      const sentStarter = starting ?? starter;
      if ((!text && photos.length === 0) || busy.current || reading.length > 0) return;
      busy.current = true;
      // The same words and photos after a failure are the same Turn (constitution 3.4).
      const resend =
        failure !== null &&
        failure.text === text &&
        failure.photos.length === photos.length &&
        failure.photos.every((p, i) => p === photos[i]);
      const id = resend ? failure.id : crypto.randomUUID();
      const conversationId = chat.id;
      const sentPhotos = photos;
      const fail = (message: string) => {
        setFailure({ id, text, photos: sentPhotos, message });
        // Words typed while the reply was on its way stay; only an empty box gets these back.
        setDraft((now) => (now.trim() ? now : text));
      };
      setFailure(null);
      setDraft((now) => (now.trim() === text ? "" : now));
      setPending({
        id,
        conversationId,
        text,
        photos: sentPhotos.length,
        agentTurnId: null,
        calls: [],
        step: null,
        drafted: null,
        reply: "",
        phase: "sending",
      });
      // What has streamed, kept here too so it can be remembered when the reply ends.
      const streamed = {
        id,
        conversationId,
        text,
        photos: sentPhotos.length,
        agentTurnId: null as string | null,
        calls: [] as ToolCallEvent[],
        drafted: null as DraftedLines | null,
      };
      // The done reply's tool calls, once it is known to be done.
      let answered: { tool: string; status: string; offer_id?: string | null }[] | null = null;
      const update = (change: (p: Pending) => Pending) =>
        setPending((p) => (p && p.id === id ? change(p) : p));
      try {
        const end = await sendTurn(
          {
            id,
            text,
            conversation_id: conversationId,
            ...(sentPhotos.length ? { photos: sentPhotos.map((p) => p.base64) } : {}),
            ...(sentStarter ? { starter: sentStarter } : {}),
          },
          {
            onStarted: (e) => {
              streamed.agentTurnId = e.agent_turn_id;
              // The server has the chat now: it is no longer fresh.
              setChat((now) => (now.id === conversationId ? { ...now, fresh: false } : now));
              update((p) => ({ ...p, agentTurnId: e.agent_turn_id, phase: "streaming" }));
            },
            onToolStart: (e) => update((p) => ({ ...p, step: e.tool })),
            onToolCall: (e) => {
              streamed.calls = [...streamed.calls, e];
              update((p) => ({ ...p, step: null, calls: [...p.calls, e] }));
            },
            onOffer: (e) => {
              streamed.drafted = addDrafted(streamed.drafted, e);
              update((p) => ({ ...p, drafted: addDrafted(p.drafted, e) }));
            },
            onText: (delta) => update((p) => ({ ...p, step: null, reply: p.reply + delta })),
          },
        );
        remember(queryClient, streamed, end);
        if (end.type === "error") fail(end.message);
        else answered = streamed.calls;
      } catch (error) {
        const next = classify(error, resend);
        if ("refused" in next) {
          fail(next.refused);
        } else {
          update((p) => ({ ...p, phase: "recovering" }));
          const outcome = await recover(queryClient, conversationId, id, next.recover.sentForSure);
          const message = OUTCOME_MESSAGE[outcome];
          if (message) fail(message);
          else {
            const saved = queryClient.getQueryData<Conversation | null>(
              conversationKey(conversationId),
            );
            answered = (saved && replyTo(saved.turns, id)?.tool_calls) ?? [];
          }
        }
      } finally {
        // Free the composer before the re-read: a send right after a reply is never dropped.
        setPending(null);
        busy.current = false;
      }
      if (sentStarter && answered) {
        // The reply offered the draft: the interview or drafting is over.
        const offered = answered.some((c) => c.offer_id);
        // Only the start this reply carried: End, or closing, while it ran stays ended.
        setStarter((now) => (now === sentStarter && offered ? null : now));
      }
      if (sentPhotos.length && answered) {
        // Kept for the answer to a question; otherwise the photos have done their work.
        const asked = asksQuestion(answered);
        setCarried(asked);
        if (!asked) setPhotos((now) => (now === sentPhotos ? [] : now));
      }
      await settle();
    },
    [chat.id, failure, photos, reading, starter, queryClient, settle],
  );

  // A photo's object URL goes when it is removed or sent for good; the photos
  // still attached keep theirs. All go when Tell Koach unmounts.
  const shown = useRef<MealPhoto[]>([]);
  useEffect(() => {
    for (const p of shown.current) if (!photos.includes(p)) dropPhoto(p);
    shown.current = photos;
  }, [photos]);
  useEffect(
    () => () => {
      for (const p of shown.current) dropPhoto(p);
    },
    [],
  );

  /** Stop the reply on its way: the words so far are its reply (T81). */
  const stop = useCallback(async () => {
    const agentTurnId = pending?.agentTurnId;
    if (!agentTurnId) return;
    await apiFetch("/api/conversation/turns/{agent_turn_id}/stop", {
      method: "post",
      params: { agent_turn_id: agentTurnId },
    }).catch(() => {});
  }, [pending?.agentTurnId]);

  /** Write in another conversation, or a new one; refused while a reply runs. */
  const switchTo = useCallback((id: string | null) => {
    if (busy.current) return false;
    setChat(id === null ? newChat() : { id, fresh: false });
    setFailure(null);
    setCarried(false);
    return true;
  }, []);

  return {
    chat,
    switchTo,
    draft,
    setDraft,
    pending,
    failure,
    send,
    stop,
    photos,
    photoError,
    carried: carried && photos.length > 0,
    /** Previews of chosen photos still being read; Send waits for them. */
    reading,
    attach,
    /** The interview or skill drafting under way, if any. */
    starter,
    /** Start the interview or skill drafting with the person's first words. */
    begin: useCallback(
      (next: Starter, text: string) => {
        setStarter(next);
        // A reply still on its way: the opening words wait in the box to send.
        if (busy.current) setDraft(text);
        else void send(text, next);
      },
      [send],
    ),
    /** Stop the interview or drafting: later messages are ordinary ones. */
    endStarter: useCallback(() => setStarter(null), []),
    /** Drop one photo, or all; a failed send that carried them goes too. */
    removePhoto: useCallback((photo?: MealPhoto) => {
      setPhotoError(null);
      if (!photo) {
        removals.current += 1;
        setReading([]);
      }
      setPhotos((now) => (photo ? now.filter((p) => p !== photo) : []));
      setCarried(false);
      setFailure((now) => (now?.photos.length ? null : now));
    }, []),
  };
}
