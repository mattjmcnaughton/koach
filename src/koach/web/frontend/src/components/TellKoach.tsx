import { ConversationSheet } from "@/features/conversation/ConversationSheet";
import { PhotoButton } from "@/features/conversation/PhotoButton";
import { AGENT_NAME, conversationsKey } from "@/features/conversation/conversation";
import "@/features/conversation/conversation.css";
import { useTellKoach } from "@/features/conversation/useTellKoach";
import type { Starter } from "@/lib/agentStream";
import { apiFetch } from "@/lib/api";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  type ReactNode,
  createContext,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

// The Tell Koach bar on every screen (UI-9): above the tabs on a phone, at the
// foot of the screen's column from md up. Tapping it opens Koach as a sheet
// over the current screen; from 1100px it docks beside the screen with the
// conversation list as its own column (T81). The draft and a reply on its way
// live here, above the sheet, so closing the sheet loses neither (NFR-3).
//
// Which conversation opens (core refactor plan 4.2, ADR 0017):
// - a purpose wins: an offer opens its conversation at its Turn, "Tell Koach
//   how it went" starts a new chat, and a reply still on its way reopens its
//   conversation;
// - otherwise the newest conversation the person started resumes if its last
//   message was under 2 hours ago, else a new chat starts, made only by its
//   first message.
// Above the bar, a screen may mount its quick-add chips into QUICK_ADD_SLOT.

/** Where a screen mounts its quick-add chips, above the bar (UI-10): Today's. */
export const QUICK_ADD_SLOT = "quick-add";

/** A Turn to open the conversation at, ringed, and when its offer was drafted. */
export interface ConversationFocus {
  turnId: string;
  /** The offer's `created_at`: reading Turns before it finds a Turn older than those loaded. */
  at: string;
  /** The conversation the Turn is in. */
  conversationId?: string | null;
}

/** An interview or skill drafting to start as the sheet opens, with its first words. */
export interface ConversationStart {
  starter: Starter;
  text: string;
}

export type Opened = {
  focus: ConversationFocus | null;
  start?: ConversationStart;
  /** The list, or the list filtered to open offers, instead of a chat. */
  list?: "all" | "offers";
  /** A new chat, with these words typed ready to finish. */
  fresh?: string;
  /** Each open is its own: the same request twice still opens again. */
  key: number;
} | null;

const Opener = createContext<{
  opened: Opened;
  open: (focus?: ConversationFocus) => void;
  /** Open the list of conversations, or only those with open offers. */
  openList: (filter?: "all" | "offers") => void;
  /** Start a new chat with words already typed, such as "Upper A: as planned, except ". */
  openNew: (typed: string) => void;
  /** Open the conversation and send a Turn that starts the interview or drafting (Q12). */
  start: (start: ConversationStart) => void;
  close: () => void;
} | null>(null);

/** Whether Koach is open, and how; above every screen. */
export function ConversationOpener({ children }: { children: ReactNode }) {
  const [opened, setOpened] = useState<Opened>(null);
  const value = useMemo(
    () => ({
      opened,
      open: (focus?: ConversationFocus) => setOpened({ focus: focus ?? null, key: Date.now() }),
      openList: (filter: "all" | "offers" = "all") =>
        setOpened({ focus: null, list: filter, key: Date.now() }),
      openNew: (typed: string) => setOpened({ focus: null, fresh: typed, key: Date.now() }),
      start: (start: ConversationStart) =>
        setOpened({ focus: null, start, fresh: "", key: Date.now() }),
      close: () => setOpened(null),
    }),
    [opened],
  );
  return <Opener.Provider value={value}>{children}</Opener.Provider>;
}

/** Open or close Koach: at a Turn, as Today's offer line does (UI-2), or to type. */
export function useConversationOpener() {
  const opener = useContext(Opener);
  if (!opener) throw new Error("useConversationOpener needs a ConversationOpener above it");
  return opener;
}

function HistoryIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="size-5" fill="none">
      <path
        d="M3 12a9 9 0 1 0 2.6-6.4L3 8M3 3v5h5M12 7v5l3 2"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export { HistoryIcon };

export function TellKoach() {
  const queryClient = useQueryClient();
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => apiFetch("/api/profile") });
  const tell = useTellKoach();
  const { opened, open, openList, close } = useConversationOpener();
  const start = opened?.start;
  const { begin, switchTo, setDraft } = tell;
  // The chat a plain open resumed, for its "Resumed" strip; null when it started fresh.
  const [resumed, setResumed] = useState<string | null>(null);
  const [ready, setReady] = useState(false);

  // Decide the chat each time Koach opens. A reply on its way keeps its chat:
  // `switchTo` refuses while one runs.
  // biome-ignore lint/correctness/useExhaustiveDependencies: once per open.
  useEffect(() => {
    if (!opened) return;
    setResumed(null);
    if (opened.list) {
      setReady(true);
      return;
    }
    if (opened.focus?.conversationId) {
      switchTo(opened.focus.conversationId);
      setReady(true);
      return;
    }
    if (opened.fresh !== undefined) {
      if (switchTo(null) && opened.fresh) setDraft(opened.fresh);
      setReady(true);
      return;
    }
    // A send that failed keeps its chat too, so Send again goes where it was written.
    if (tell.pending || tell.failure) {
      setReady(true);
      return;
    }
    setReady(false);
    let live = true;
    queryClient
      .fetchQuery({
        queryKey: [...conversationsKey, "all"],
        queryFn: () => apiFetch("/api/conversations"),
        staleTime: 0,
      })
      .then((listing) => {
        if (!live) return;
        if (listing.resume) {
          switchTo(listing.resume);
          setResumed(listing.resume);
        } else if (!tell.chat.fresh) switchTo(null);
      })
      .catch(() => {})
      .finally(() => live && setReady(true));
    return () => {
      live = false;
    };
  }, [opened?.key]);

  // Sent once per start, the Turn that begins it; `begin` changes with each send.
  const begun = useRef<ConversationStart | null>(null);
  useEffect(() => {
    if (!start || !ready || begun.current === start) return;
    begun.current = start;
    begin(start.starter, start.text);
  }, [start, begin, ready]);

  const label = tell.draft.trim() || `Tell ${AGENT_NAME}…`;
  return (
    <div className="tell-koach-dock">
      <div id={QUICK_ADD_SLOT} className="mx-auto max-w-lg md:max-w-none" />
      <div className="mx-auto flex max-w-lg items-center gap-2 md:max-w-none">
        <div className="flex min-h-11 w-full min-w-0 items-center rounded-2xl border border-edge bg-card pr-0.5 shadow-soft [@media(hover:hover)]:hover:border-pine">
          <button
            type="button"
            aria-haspopup="dialog"
            onClick={() => open()}
            className="flex min-h-11 min-w-0 flex-1 items-center gap-2 pl-3 text-left text-base"
          >
            <span className="size-2 shrink-0 rounded-full bg-plum" aria-hidden="true" />
            <span className={`truncate ${tell.draft.trim() ? "text-ink" : "text-faint"}`}>
              {label}
            </span>
            {tell.pending && (
              <output className="ml-auto shrink-0 pr-1 text-xs text-muted">
                {AGENT_NAME} is answering…
              </output>
            )}
            {!tell.pending && tell.failure && (
              <span className="ml-auto shrink-0 pr-1 text-xs font-semibold text-danger">
                Not sent
              </span>
            )}
          </button>
          <button
            type="button"
            aria-label="Past conversations"
            onClick={() => openList()}
            className="grid size-11 shrink-0 place-items-center rounded-xl text-muted [@media(hover:hover)]:hover:bg-cream"
          >
            <HistoryIcon />
          </button>
        </div>
        <PhotoButton
          onPhotos={(files) => {
            open();
            void tell.attach(files);
          }}
        />
      </div>
      {opened && profile.data && (
        <ConversationSheet
          key={opened.key}
          tell={tell}
          ready={ready}
          resumed={resumed !== null && resumed === tell.chat.id}
          units={profile.data.units}
          timeZone={profile.data.time_zone}
          focus={opened.focus}
          list={opened.list ?? null}
          onClose={() => {
            tell.removePhoto();
            tell.endStarter();
            close();
          }}
        />
      )}
    </div>
  );
}
