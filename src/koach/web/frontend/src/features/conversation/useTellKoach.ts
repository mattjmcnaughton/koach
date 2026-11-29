import { type Starter, StreamDropped, type ToolCallEvent, sendTurn } from "@/lib/agentStream";
import { ApiError, apiFetch } from "@/lib/api";
import { type MealPhoto, dropPhoto, readMealPhoto } from "@/lib/mealPhoto";
import { type QueryClient, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  AGENT_ID,
  AGENT_NAME,
  type Conversation,
  type Turn,
  asksQuestion,
  replyTo,
} from "./conversation";
import { type DraftedLines, addDrafted, draftingOffer } from "./offers/offers";

export const conversationKey = ["conversation"] as const;

/** The person's Turn while its reply is on its way, and what has streamed of it. */
export interface Pending {
  id: string;
  text: string;
  photo: boolean;
  agentTurnId: string | null;
  calls: ToolCallEvent[];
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
  /** The photo it was sent with: the same words and photo are the same Turn. */
  photo: MealPhoto | null;
  message: string;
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

const readConversation = () => apiFetch("/api/conversation");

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
  id: string,
  sentForSure: boolean,
): Promise<Outcome> {
  const until = Date.now() + RECOVER_FOR_MS;
  let seen = sentForSure;
  for (;;) {
    try {
      const data = await readConversation();
      queryClient.setQueryData(conversationKey, data);
      if (!data.turns.some((t) => t.id === id)) return "not_reached";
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
    text: string;
    photo: boolean;
    agentTurnId: string | null;
    calls: ToolCallEvent[];
    drafted: DraftedLines | null;
  },
  end: { type: "done"; text: string } | { type: "error" },
) {
  const { id, text, photo, agentTurnId, calls, drafted } = streamed;
  if (agentTurnId === null) return;
  queryClient.setQueryData<Conversation>(conversationKey, (data) => {
    if (!data || data.turns.some((t) => t.id === agentTurnId)) return data;
    const now = new Date().toISOString();
    const person: Turn = {
      id,
      author: "person",
      agent_id: null,
      agent_name: null,
      reply_to: null,
      text: text || null,
      photo_sent: photo,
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
      photo_sent: false,
      kind: "reply",
      status: end.type === "done" ? "done" : "failed",
      started_at: now,
      tool_calls: calls.map(({ type: _, ...call }) => call),
      // Its offer stays on screen as drafted until the re-read shows it open.
      offer: end.type === "done" && drafted ? draftingOffer(drafted, agentTurnId, AGENT_ID) : null,
    };
    const known = data.turns.some((t) => t.id === id);
    return { ...data, turns: [...data.turns, ...(known ? [] : [person]), agent] };
  });
}

/** The conversation, re-read every few seconds while a reply runs that this page isn't following. */
export function useConversation(following: boolean) {
  return useQuery({
    queryKey: conversationKey,
    queryFn: readConversation,
    refetchInterval: (query) =>
      !following && query.state.data?.turns.some((t) => t.status === "running") ? 2_000 : false,
  });
}

/**
 * Tell Koach: the draft, an attached meal photo, the Turn on its way, and the
 * last send that failed. It lives above the sheet, so closing the sheet keeps
 * the draft and lets a reply finish; closing drops the photo (constitution 5.3).
 *
 * The server never keeps a photo, so the photo stays here until a reply that
 * did not end in a clarifying question is done: an answer to the question is
 * sent with it again, and the agent carries on with the same photo (TDD 8).
 */
export function useTellKoach() {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState<Pending | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [photo, setPhoto] = useState<MealPhoto | null>(null);
  const [photoError, setPhotoError] = useState<string | null>(null);
  // The photo went with a Turn that asked a question, and goes again with the answer.
  const [carried, setCarried] = useState(false);
  // The interview or skill drafting under way: each answer carries it until a
  // reply offers the draft, or the person ends it (TDD R2 6.6).
  const [starter, setStarter] = useState<Starter | null>(null);
  const busy = useRef(false);

  /** Attach a photo the person took or chose. */
  const attach = useCallback(async (file: File) => {
    setPhotoError(null);
    try {
      const read = await readMealPhoto(file);
      setPhoto(read);
      setCarried(false);
    } catch {
      setPhotoError("That photo couldn't be read. Try another photo.");
    }
  }, []);

  const settle = useCallback(async () => {
    // Whatever the reply recorded or changed shows everywhere at once.
    await Promise.all(
      [
        conversationKey,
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
      if ((!text && !photo) || busy.current) return;
      busy.current = true;
      // The same words and photo after a failure are the same Turn (constitution 3.4).
      const resend = failure !== null && failure.text === text && failure.photo === photo;
      const id = resend ? failure.id : crypto.randomUUID();
      const sentPhoto = photo;
      const fail = (message: string) => {
        setFailure({ id, text, photo: sentPhoto, message });
        // Words typed while the reply was on its way stay; only an empty box gets these back.
        setDraft((now) => (now.trim() ? now : text));
      };
      setFailure(null);
      setDraft((now) => (now.trim() === text ? "" : now));
      setPending({
        id,
        text,
        photo: sentPhoto !== null,
        agentTurnId: null,
        calls: [],
        drafted: null,
        reply: "",
        phase: "sending",
      });
      // What has streamed, kept here too so it can be remembered when the reply ends.
      const streamed = {
        id,
        text,
        photo: sentPhoto !== null,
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
            ...(sentPhoto ? { photo: sentPhoto.base64 } : {}),
            ...(sentStarter ? { starter: sentStarter } : {}),
          },
          {
            onStarted: (e) => {
              streamed.agentTurnId = e.agent_turn_id;
              update((p) => ({ ...p, agentTurnId: e.agent_turn_id, phase: "streaming" }));
            },
            onToolCall: (e) => {
              streamed.calls = [...streamed.calls, e];
              update((p) => ({ ...p, calls: [...p.calls, e] }));
            },
            onOffer: (e) => {
              streamed.drafted = addDrafted(streamed.drafted, e);
              update((p) => ({ ...p, drafted: addDrafted(p.drafted, e) }));
            },
            onText: (delta) => update((p) => ({ ...p, reply: p.reply + delta })),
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
          const outcome = await recover(queryClient, id, next.recover.sentForSure);
          const message = OUTCOME_MESSAGE[outcome];
          if (message) fail(message);
          else {
            const saved = queryClient.getQueryData<Conversation>(conversationKey);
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
      if (sentPhoto && answered) {
        // Kept for the answer to a question; otherwise the photo has done its work.
        const asked = asksQuestion(answered);
        setCarried(asked);
        if (!asked) setPhoto((now) => (now === sentPhoto ? null : now));
      }
      await settle();
    },
    [failure, photo, starter, queryClient, settle],
  );

  // A photo's object URL goes when it is replaced, removed or sent for good.
  useEffect(() => () => dropPhoto(photo), [photo]);

  return {
    draft,
    setDraft,
    pending,
    failure,
    send,
    photo,
    photoError,
    carried: carried && photo !== null,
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
    /** Drop the photo; a failed send that carried it goes too, as it cannot be sent again. */
    removePhoto: useCallback(() => {
      setPhotoError(null);
      setPhoto(null);
      setCarried(false);
      setFailure((now) => (now?.photo ? null : now));
    }, []),
  };
}
