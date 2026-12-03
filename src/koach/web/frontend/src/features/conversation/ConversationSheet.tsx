import { type ConversationFocus, HistoryIcon } from "@/components/TellKoach";
import type { Units } from "@/features/log/measurements";
import { todayIn } from "@/features/log/measurements";
import { apiFetch } from "@/lib/api";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Fragment, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { AttachedPhotos, PhotoButton } from "./PhotoButton";
import { AgentTurn, PersonBubble } from "./TurnItem";
import {
  AGENT_ID,
  AGENT_NAME,
  LIST_PAGE,
  STARTS,
  type Summary,
  agentModeLabels,
  ago,
  answers,
  asksQuestion,
  conversationsKey,
  dayLabel,
  isExternal,
  localParts,
  previewLine,
  showsMic,
} from "./conversation";
import "./conversation.css";
import { draftingOffer } from "./offers/offers";
import type { useTellKoach } from "./useTellKoach";
import { useConversation, useConversations } from "./useTellKoach";

type TellKoach = ReturnType<typeof useTellKoach>;

/** From this width Koach docks beside the screen, with the list as its own column (T81). */
const DOCKED = "(min-width: 1100px)";
const BLOCKED = `${AGENT_NAME} is still answering. Switch chats when it's done.`;

/**
 * Keeps the sheet inside the visual viewport, which a phone keyboard shrinks,
 * so the composer sits just above the keyboard and the header stays on screen.
 */
function useVisualViewport(sheet: React.RefObject<HTMLElement | null>, onFit: () => void) {
  // biome-ignore lint/correctness/useExhaustiveDependencies: onFit reads only refs.
  useEffect(() => {
    const viewport = window.visualViewport;
    const el = sheet.current;
    if (!viewport || !el) return;
    const fit = () => {
      el.style.setProperty("--vvh", `${viewport.height}px`);
      el.style.setProperty("--vvtop", `${viewport.offsetTop}px`);
      // A keyboard takes more than a fifth of the screen; the home indicator is under it.
      el.toggleAttribute("data-keyboard", viewport.height < window.innerHeight * 0.8);
      requestAnimationFrame(onFit);
    };
    fit();
    viewport.addEventListener("resize", fit);
    viewport.addEventListener("scroll", fit);
    return () => {
      viewport.removeEventListener("resize", fit);
      viewport.removeEventListener("scroll", fit);
    };
  }, []);
}

function useWide(): boolean {
  const [wide, setWide] = useState(() => window.matchMedia?.(DOCKED).matches ?? false);
  useEffect(() => {
    const query = window.matchMedia?.(DOCKED);
    if (!query) return;
    const change = () => setWide(query.matches);
    query.addEventListener("change", change);
    return () => query.removeEventListener("change", change);
  }, []);
  return wide;
}

type Recognition = {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
};

function recognizer(): (new () => Recognition) | null {
  const w = window as unknown as {
    SpeechRecognition?: new () => Recognition;
    webkitSpeechRecognition?: new () => Recognition;
  };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

/**
 * Dictation into the box, in the browser, where it can (T81). Never on iPhone:
 * the keyboard's dictation key is the voice there. No audio leaves the page
 * through Koach, and nothing is stored.
 */
function useDictation(onWords: (words: string) => void) {
  const [listening, setListening] = useState(false);
  const live = useRef<Recognition | null>(null);
  const Make = recognizer();
  const available = showsMic(navigator.userAgent, navigator.maxTouchPoints ?? 0, Make !== null);
  const toggle = () => {
    if (live.current) {
      live.current.stop();
      return;
    }
    if (!Make) return;
    const r = new Make();
    r.continuous = false;
    r.interimResults = false;
    r.lang = navigator.language;
    r.onresult = (event) => {
      const words = Array.from(event.results)
        .map((result) => result[0]?.transcript ?? "")
        .join(" ")
        .trim();
      if (words) onWords(words);
    };
    r.onend = () => {
      live.current = null;
      setListening(false);
    };
    live.current = r;
    setListening(true);
    r.start();
  };
  useEffect(() => () => live.current?.stop(), []);
  return { available, listening, toggle };
}

function Icon({ d, className = "size-5" }: { d: string; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className={className} fill="none">
      <path
        d={d}
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

const PLUS = "M12 5v14M5 12h14";
const CLOSE = "M6 6l12 12M18 6L6 18";
const SEND = "M5 12h13M13 6l6 6-6 6";
const DOWN = "M6 9l6 6 6-6";
const BACK = "M15 6l-6 6 6 6";
const ARCHIVE = "M4 5h16v4H4zM6 9v10h12V9M10 13h4";
const MIC = "M12 3a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3zM5 11a7 7 0 0 0 14 0M12 18v3";

const iconButton =
  "grid size-11 shrink-0 place-items-center rounded-full text-muted [@media(hover:hover)]:hover:bg-cream";

/** A conversation's mark: K for Koach's, S for a suggestion's, an agent's initial. */
function Mark({ summary }: { summary: Pick<Summary, "started_by" | "agent_name"> }) {
  const external = summary.started_by === "external_agent";
  const suggestion = summary.started_by === "suggestion_run";
  return (
    <span
      aria-hidden="true"
      className={`grid size-7 shrink-0 place-items-center rounded-full text-xs font-semibold ${
        external ? "bg-ink text-cream" : suggestion ? "bg-sage text-white" : "bg-plum text-white"
      }`}
    >
      {external ? (summary.agent_name ?? "A").charAt(0).toUpperCase() : suggestion ? "S" : "K"}
    </span>
  );
}

/** One row of the list: who started it, its title, its last words, and an open offer. */
function Row({
  summary,
  current,
  timeZone,
  onOpen,
  onArchive,
}: {
  summary: Summary;
  current: boolean;
  timeZone: string;
  onOpen: () => void;
  onArchive?: () => void;
}) {
  const when = summary.last_turn_at ?? summary.created_at;
  const at = localParts(when, timeZone);
  const today = todayIn(timeZone);
  return (
    <li className={`flex items-center ${current ? "bg-pine-soft" : ""}`}>
      <button
        type="button"
        onClick={onOpen}
        aria-current={current ? "true" : undefined}
        className="flex min-h-14 min-w-0 flex-1 items-center gap-2.5 py-2.5 pr-1 pl-4 text-left [@media(hover:hover)]:hover:bg-cream/60"
      >
        <Mark summary={summary} />
        <span className="min-w-0 flex-1">
          <span className="flex items-center gap-1.5">
            <span className="truncate text-[0.95rem] font-semibold">{summary.title}</span>
            {summary.unread && (
              <span className="size-2 shrink-0 rounded-full bg-plum">
                <span className="sr-only">New</span>
              </span>
            )}
          </span>
          <span className="block truncate text-sm text-muted">{previewLine(summary.preview)}</span>
        </span>
        <span className="grid shrink-0 justify-items-end gap-1 self-start pt-0.5 text-2xs text-faint">
          {at.date === today ? at.time : dayLabel(at.date, today)}
          {summary.open_offers > 0 && (
            <span className="rounded-full bg-plum-soft px-2 py-px font-bold text-plum">
              {summary.open_offers > 1 ? `${summary.open_offers} offers` : "Offer"}
            </span>
          )}
        </span>
      </button>
      {onArchive && (
        <button
          type="button"
          onClick={onArchive}
          aria-label={`Archive ${summary.title}`}
          className={iconButton}
        >
          <Icon d={ARCHIVE} className="size-[1.1rem]" />
        </button>
      )}
    </li>
  );
}

/** The list: All or Open offers, grouped by day, newest first (T81). */
function ConversationList({
  current,
  timeZone,
  filter,
  setFilter,
  onOpen,
  archive,
}: {
  current: string | null;
  timeZone: string;
  filter: "all" | "offers";
  setFilter: (f: "all" | "offers") => void;
  onOpen: (summary: Summary) => void;
  archive: boolean;
}) {
  const queryClient = useQueryClient();
  const all = useConversations(false);
  const shown = useConversations(filter === "offers");
  const today = todayIn(timeZone);
  // Older pages, read on request past the first (the list pages by last Turn).
  const [older, setOlder] = useState<{ rows: Summary[]; more: boolean; loading: boolean }>({
    rows: [],
    more: true,
    loading: false,
  });
  // biome-ignore lint/correctness/useExhaustiveDependencies: a new filter starts over.
  useEffect(() => setOlder({ rows: [], more: true, loading: false }), [filter]);
  const first = shown.data?.conversations ?? [];
  const rows = [...first, ...older.rows.filter((o) => !first.some((r) => r.id === o.id))];
  const canShowOlder = older.more && first.length >= LIST_PAGE;
  const showOlder = () => {
    const last = rows[rows.length - 1];
    if (!last) return;
    setOlder((now) => ({ ...now, loading: true }));
    void apiFetch("/api/conversations", {
      query: {
        before: last.last_turn_at ?? last.created_at,
        ...(filter === "offers" ? { open_offers: "true" } : {}),
      },
    })
      .then((page) =>
        setOlder((now) => ({
          rows: [...now.rows, ...page.conversations],
          more: page.conversations.length >= LIST_PAGE,
          loading: false,
        })),
      )
      .catch(() => setOlder((now) => ({ ...now, loading: false })));
  };
  const offers = all.data?.open_offers ?? 0;
  let group = "";
  return (
    <>
      <fieldset className="flex gap-1.5 border-0 px-4 pt-2.5 pb-1">
        <legend className="sr-only">Show</legend>
        {(["all", "offers"] as const).map((f) => (
          <button
            key={f}
            type="button"
            aria-pressed={filter === f}
            onClick={() => setFilter(f)}
            className="min-h-9 rounded-full px-3 text-sm font-semibold text-muted ring-1 ring-line-strong ring-inset aria-pressed:bg-ink aria-pressed:text-cream aria-pressed:ring-0"
          >
            {f === "all" ? "All" : `Open offers${offers ? ` · ${offers}` : ""}`}
          </button>
        ))}
      </fieldset>
      <div className="min-h-0 flex-1 overflow-y-auto">
        {shown.isError ? (
          <div role="alert" className="m-4 rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
            <p>{AGENT_NAME} couldn't load your conversations.</p>
            <button
              type="button"
              onClick={() => shown.refetch()}
              className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
            >
              Load again
            </button>
          </div>
        ) : !shown.data ? (
          <p className="px-4 py-3 text-sm text-muted">Loading conversations…</p>
        ) : rows.length === 0 ? (
          <p className="px-4 py-3 text-sm text-muted">
            {filter === "offers" ? "No open offers." : "No conversations yet."}
          </p>
        ) : (
          <ul aria-label="Conversations">
            {rows.map((summary) => {
              const day = dayLabel(
                localParts(summary.last_turn_at ?? summary.created_at, timeZone).date,
                today,
              );
              const heading = ["Today", "Yesterday"].includes(day) ? day : "Earlier";
              const starts = heading !== group;
              group = heading;
              return (
                <Fragment key={summary.id}>
                  {starts && (
                    <li className="px-4 pt-3.5 pb-1 text-xs font-bold text-faint">{heading}</li>
                  )}
                  <Row
                    summary={summary}
                    current={summary.id === current}
                    timeZone={timeZone}
                    onOpen={() => onOpen(summary)}
                    onArchive={
                      archive
                        ? () =>
                            void apiFetch("/api/conversations/{conversation_id}", {
                              method: "patch",
                              params: { conversation_id: summary.id },
                              body: { archived: true, seen: false },
                            }).then(() =>
                              queryClient.invalidateQueries({ queryKey: conversationsKey }),
                            )
                        : undefined
                    }
                  />
                </Fragment>
              );
            })}
          </ul>
        )}
        {canShowOlder && (
          <button
            type="button"
            disabled={older.loading}
            onClick={showOlder}
            className="mx-4 mt-2 inline-flex min-h-11 items-center text-sm font-semibold text-pine underline underline-offset-2"
          >
            {older.loading ? "Loading older…" : "Show older conversations"}
          </button>
        )}
        <p className="px-4 py-3.5 text-xs text-faint">
          Archived conversations are not listed. Nothing is deleted.
        </p>
      </div>
    </>
  );
}

/**
 * Koach: a tall sheet over any screen on a phone, a panel docked beside the
 * screen from 1100px with the list as its own column (UI-9, T81). It shows one
 * conversation with the composer at its foot, or the list of conversations.
 */
export function ConversationSheet({
  tell,
  ready,
  resumed,
  units,
  timeZone,
  focus,
  list,
  onClose,
}: {
  tell: TellKoach;
  /** Which chat opens is decided: until then the log waits. */
  ready: boolean;
  /** The chat was resumed by the 2-hour rule, so a strip says so, with New chat. */
  resumed: boolean;
  units: Units;
  timeZone: string;
  /** The Turn to open at, ringed: an offer's (UI-2). */
  focus?: ConversationFocus | null;
  /** Open on the list, or on the list of open offers. */
  list: "all" | "offers" | null;
  onClose: () => void;
}) {
  const {
    chat,
    switchTo,
    pending,
    failure,
    draft,
    setDraft,
    send,
    stop,
    photos,
    photoError,
    carried,
    attach,
    removePhoto,
    starter,
    begin,
    endStarter,
  } = tell;
  const queryClient = useQueryClient();
  const wide = useWide();
  const [view, setView] = useState<"chat" | "list">(list ? "list" : "chat");
  const [filter, setFilter] = useState<"all" | "offers">(list ?? "all");
  const [recentsOpen, setRecentsOpen] = useState(false);
  const [blocked, setBlocked] = useState(false);
  const [focused, setFocused] = useState<ConversationFocus | null>(focus ?? null);
  const following = pending !== null && pending.conversationId === chat.id;
  const conversation = useConversation(chat.fresh ? null : chat.id, following);
  const recent = useConversations(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const log = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const dictation = useDictation((words) =>
    setDraft((now) => (now.trim() ? `${now.trimEnd()} ${words}` : words)),
  );
  // Follow the newest words unless the person has scrolled up to read.
  const follow = useRef(true);
  // When the person last scrolled or pressed in the log themselves.
  const lastTouch = useRef(Number.NEGATIVE_INFINITY);
  const touched = () => {
    lastTouch.current = performance.now();
  };
  const toEnd = () => {
    const el = log.current;
    if (el && follow.current) el.scrollTop = el.scrollHeight;
  };
  useVisualViewport(dialog, toEnd);

  // Docked, the screen stays usable beside it; as a sheet, it is modal.
  useLayoutEffect(() => {
    const el = dialog.current;
    if (!el) return;
    if (el.open) el.close();
    if (wide) el.show();
    else el.showModal();
  }, [wide]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: on opening only.
  useLayoutEffect(() => {
    const el = dialog.current;
    const opener = document.activeElement as HTMLElement | null;
    // Opened from the bar to type: straight into the box, with the phone's keyboard.
    // Opened at an offer or on the list, the keyboard stays down.
    if (focus || list) el?.focus();
    else input.current?.focus();
    return () => {
      if (opener?.isConnected) opener.focus();
    };
  }, []);

  const data = conversation.data;
  // An agent's or a suggestion's conversation, opened: its dot goes (T81).
  // biome-ignore lint/correctness/useExhaustiveDependencies: once per conversation read.
  useEffect(() => {
    if (!data || data.started_by === "person" || view !== "chat") return;
    void apiFetch("/api/conversations/{conversation_id}", {
      method: "patch",
      params: { conversation_id: data.id },
      body: { seen: true },
    }).then(() => queryClient.invalidateQueries({ queryKey: conversationsKey }));
  }, [data?.id, view]);

  const focusTurnId = focused?.turnId ?? null;
  const latest = data?.turns;
  // A focused Turn older than the latest Turns: read the few up to its offer.
  const missing = !!focused && !!latest && !latest.some((t) => t.id === focused.turnId);
  const setting = useQuery({
    queryKey: ["agent-mode"],
    queryFn: () => apiFetch("/api/agent-mode"),
  });
  const earlier = useQuery({
    queryKey: ["conversation", chat.id, "at", focusTurnId],
    enabled: missing,
    queryFn: () =>
      apiFetch("/api/conversations/{conversation_id}", {
        params: { conversation_id: chat.id },
        // Its Turn started before the offer was drafted, so it is the newest of these.
        query: { before: focused?.at ?? "", limit: "6" },
      }),
  });

  // Opened at a Turn: centre it once it is on screen, and stop following the end.
  const centred = useRef<string | null>(null);
  // biome-ignore lint/correctness/useExhaustiveDependencies: centre once the Turn renders.
  useLayoutEffect(() => {
    if (!focusTurnId || centred.current === focusTurnId) return;
    const turn = document.getElementById(`turn-${focusTurnId}`);
    if (!turn) return;
    centred.current = focusTurnId;
    follow.current = false;
    turn.scrollIntoView({ block: "center" });
  }, [data, earlier.data, view]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: follow whenever the log changes.
  useLayoutEffect(toEnd, [data, pending, view]);

  /** Open a conversation from the list or the recents, at its offer from the offers filter. */
  const openChat = (summary: Summary | null, atOffer = false) => {
    setRecentsOpen(false);
    if (!switchTo(summary?.id ?? null)) {
      setBlocked(true);
      return;
    }
    setBlocked(false);
    follow.current = true;
    setFocused(
      atOffer && summary?.open_offer_turn_id && summary.open_offer_at
        ? { turnId: summary.open_offer_turn_id, at: summary.open_offer_at }
        : null,
    );
    setView("chat");
    if (!summary) requestAnimationFrame(() => input.current?.focus());
  };

  const loaded = latest ?? [];
  const before = missing
    ? (earlier.data?.turns ?? []).filter((t) => !loaded.some((l) => l.id === t.id))
    : [];
  const turns = [...before, ...loaded];
  // A new chat has nothing to read yet, so the pill comes from the setting.
  const mode = data?.agent_mode ?? setting.data?.agent_mode;
  const today = todayIn(timeZone);
  const shown =
    pending && following
      ? turns.filter((t) => t.id !== pending.id && t.reply_to !== pending.id)
      : turns;
  const answered = answers(shown);
  // Only the newest reply's question takes a tap, and not while one is on its way.
  const last = shown[shown.length - 1];
  const open =
    !pending && last?.author === "agent" && asksQuestion(last.tool_calls) ? last.id : null;
  const agentsOwn = data?.started_by === "external_agent";
  const title = chat.fresh ? "New chat" : (data?.title ?? "Koach");
  const others = (recent.data?.conversations ?? []).filter((c) => c.id !== chat.id);
  const lastAt = last?.started_at;
  const resize = (el: HTMLTextAreaElement) => {
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  };

  const blockedNote = blocked && pending && (
    <output className="mx-4 mt-2 block rounded-xl bg-stone-soft px-3 py-2 text-sm text-muted">
      {BLOCKED}
    </output>
  );

  const listPane = (docked: boolean) => (
    <div
      className={`flex min-h-0 flex-col ${docked ? "w-64 shrink-0 border-r border-line bg-cream/40" : "h-full"}`}
    >
      <div className="flex min-h-14 items-center gap-1 border-b border-line py-1.5 pr-1.5 pl-2">
        {!docked && (
          <button
            type="button"
            aria-label="Back to the chat"
            onClick={() => setView("chat")}
            className={iconButton}
          >
            <Icon d={BACK} />
          </button>
        )}
        <h2
          id={docked ? "conversations-title" : "conversation-title"}
          className={`min-w-0 flex-1 font-display font-semibold ${docked ? "pl-2 text-lg" : "text-xl"}`}
        >
          Conversations
        </h2>
        <button
          type="button"
          onClick={() => openChat(null)}
          aria-label={docked ? "New chat" : undefined}
          className={
            docked
              ? iconButton
              : "inline-flex min-h-9 items-center gap-1 rounded-xl bg-pine px-3 text-sm font-semibold text-white"
          }
        >
          <Icon d={PLUS} className="size-4" />
          {!docked && "New chat"}
        </button>
        {!docked && (
          <button type="button" aria-label="Close" onClick={onClose} className={iconButton}>
            <Icon d={CLOSE} />
          </button>
        )}
      </div>
      {!docked && blockedNote}
      <ConversationList
        current={chat.fresh ? null : chat.id}
        timeZone={timeZone}
        filter={filter}
        setFilter={setFilter}
        onOpen={(summary) => openChat(summary, filter === "offers")}
        archive={!docked}
      />
    </div>
  );

  const chatPane = (
    <div className="relative flex min-h-0 min-w-0 flex-1 flex-col">
      <header className="flex min-h-14 items-center gap-1 border-b border-line py-1.5 pr-1.5 pl-1.5">
        {!wide && (
          <button
            type="button"
            aria-label="Past conversations"
            onClick={() => {
              setRecentsOpen(false);
              setView("list");
            }}
            className={iconButton}
          >
            <HistoryIcon />
          </button>
        )}
        <button
          type="button"
          aria-expanded={recentsOpen}
          aria-haspopup="menu"
          onClick={() => setRecentsOpen((now) => !now)}
          className={`min-w-0 flex-1 text-left ${wide ? "pl-2.5" : ""}`}
        >
          <h2
            id="conversation-title"
            className="flex items-center gap-1 font-display text-lg font-semibold"
          >
            <span className="truncate">{title}</span>
            <Icon d={DOWN} className="size-4 shrink-0 text-faint" />
          </h2>
          {mode && (
            <span
              className={`mt-0.5 inline-block rounded-full px-2 py-px text-2xs font-semibold ${
                mode === "apply_directly" ? "bg-stone-soft text-muted" : "bg-plum-soft text-plum"
              }`}
            >
              <span className="sr-only">Agent mode: </span>
              {agentModeLabels[mode]}
            </span>
          )}
        </button>
        <button
          type="button"
          aria-label="New chat"
          onClick={() => openChat(null)}
          className={iconButton}
        >
          <Icon d={PLUS} />
        </button>
        <button type="button" aria-label="Close" onClick={onClose} className={iconButton}>
          <Icon d={CLOSE} />
        </button>
      </header>
      {recentsOpen && (
        <div
          role="menu"
          aria-label="Recent conversations"
          className="absolute inset-x-2.5 top-15 z-10 rounded-2xl bg-card py-1 shadow-[0_0_0_1px_var(--color-line),0_12px_32px_-12px_rgb(27_35_32/0.35)]"
        >
          <p className="px-4 pt-2 pb-1 text-xs font-bold text-faint">Recent</p>
          <ul>
            {others.slice(0, 4).map((summary) => (
              <Row
                key={summary.id}
                summary={summary}
                current={false}
                timeZone={timeZone}
                onOpen={() => openChat(summary)}
              />
            ))}
          </ul>
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              setRecentsOpen(false);
              setView("list");
            }}
            className="flex min-h-12 w-full items-center gap-2.5 px-4 text-sm font-semibold text-pine-strong"
          >
            <HistoryIcon />
            All conversations
          </button>
        </div>
      )}
      {blockedNote}

      <div
        ref={log}
        className="flex min-h-0 flex-1 flex-col overflow-y-auto px-5 py-3"
        // Only the person's own scroll decides whether to follow the end. The
        // browser can move the log by itself as a finished reply is swapped for
        // its saved Turn, which left the end under the composer (T86); while
        // following, such a scroll goes back to the end.
        onWheel={touched}
        onTouchMove={touched}
        onPointerDown={touched}
        onKeyDown={touched}
        onScroll={(event) => {
          const el = event.currentTarget;
          if (follow.current && performance.now() - lastTouch.current > 1000) toEnd();
          else follow.current = el.scrollHeight - el.clientHeight - el.scrollTop < 48;
        }}
      >
        {conversation.isError ? (
          <div role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
            <p>{AGENT_NAME} couldn't load the conversation.</p>
            <button
              type="button"
              onClick={() => conversation.refetch()}
              className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
            >
              Load again
            </button>
          </div>
        ) : !ready || (!chat.fresh && conversation.isLoading) ? (
          <p className="text-sm text-muted">Loading the conversation…</p>
        ) : shown.length === 0 && !following ? (
          <div className="mt-auto space-y-3">
            <p className="text-sm text-muted">
              New chat. Tell {AGENT_NAME} what you ate, how you slept or how training went. Your
              log, plans and instructions are always available to it.
            </p>
            {others.length > 0 ? (
              <>
                <p className="pt-1 text-sm font-semibold text-muted">Pick up where you left off</p>
                <ul className="overflow-hidden rounded-2xl ring-1 ring-line [&>li+li]:border-t [&>li+li]:border-line">
                  {others.slice(0, 3).map((summary) => (
                    <Row
                      key={summary.id}
                      summary={summary}
                      current={false}
                      timeZone={timeZone}
                      onOpen={() => openChat(summary)}
                    />
                  ))}
                </ul>
              </>
            ) : (
              // Q12 default: the interview starts here while there is nothing else.
              <button
                type="button"
                onClick={() => begin("interview_instructions", STARTS.interview_instructions.text)}
                className="inline-flex min-h-11 items-center gap-2 rounded-full border border-plum/30 bg-plum-soft px-4 text-sm font-semibold text-plum [@media(hover:hover)]:hover:border-plum"
              >
                <span className="size-1.5 rounded-full bg-plum" aria-hidden="true" />
                Interview me for my Instructions
              </button>
            )}
          </div>
        ) : null}
        <ol className="space-y-3" aria-label={`Conversation with ${AGENT_NAME}`}>
          {shown.map((turn, i) => {
            const at = localParts(turn.started_at, timeZone);
            const previous = i > 0 ? localParts(shown[i - 1].started_at, timeZone).date : null;
            return (
              <Fragment key={turn.id}>
                {i === before.length && i > 0 && (
                  <li className="border-t border-dashed border-line pt-2 text-center text-xs text-faint">
                    Later messages
                  </li>
                )}
                {at.date !== previous && (
                  <li className="pt-2 text-center text-xs font-semibold text-muted">
                    {dayLabel(at.date, today)}
                  </li>
                )}
                <li
                  id={`turn-${turn.id}`}
                  data-turn={turn.author}
                  aria-label={
                    turn.id === focusTurnId ? `${turn.agent_name ?? AGENT_NAME}'s offer` : undefined
                  }
                  className={
                    turn.id === focusTurnId
                      ? "rounded-2xl bg-plum-soft/50 p-2 ring-2 ring-plum/30"
                      : undefined
                  }
                >
                  {turn.author === "person" ? (
                    <PersonBubble text={turn.text} photos={turn.photo_count} />
                  ) : (
                    <AgentTurn
                      name={turn.agent_name ?? AGENT_NAME}
                      external={isExternal(turn)}
                      time={at.time}
                      calls={turn.tool_calls}
                      text={turn.text}
                      status={turn.status}
                      units={units}
                      timeZone={timeZone}
                      offer={turn.offer}
                      kind={turn.kind}
                      answer={answered.get(turn.id)}
                      onAnswer={turn.id === open ? (option) => void send(option) : undefined}
                    />
                  )}
                </li>
              </Fragment>
            );
          })}
          {pending && following && (
            <>
              <li data-turn="person">
                <PersonBubble text={pending.text || null} photos={pending.photos} />
              </li>
              <li data-turn="agent" aria-busy="true">
                <AgentTurn
                  name={AGENT_NAME}
                  external={false}
                  time={localParts(new Date().toISOString(), timeZone).time}
                  calls={pending.calls}
                  text={pending.reply || null}
                  status="streaming"
                  kind="reply"
                  units={units}
                  timeZone={timeZone}
                  step={pending.step}
                  offer={
                    pending.drafted && pending.agentTurnId
                      ? draftingOffer(pending.drafted, pending.agentTurnId, AGENT_ID)
                      : null
                  }
                />
                {pending.phase === "recovering" && (
                  <output className="mt-1 block pl-9 text-xs text-muted">
                    The connection dropped. {AGENT_NAME} is still answering; checking for the reply…
                  </output>
                )}
              </li>
            </>
          )}
        </ol>
      </div>

      {agentsOwn ? (
        <div className="conversation-foot space-y-2 border-t border-line px-4 pt-3">
          <p className="text-sm text-muted">
            Only {data?.title} writes here. Start a new chat to tell {AGENT_NAME}.
          </p>
          <button
            type="button"
            onClick={() => openChat(null)}
            className="inline-flex min-h-11 items-center gap-1.5 rounded-2xl bg-pine px-4 text-sm font-semibold text-white"
          >
            <Icon d={PLUS} className="size-4" />
            New chat
          </button>
        </div>
      ) : (
        <form
          className="conversation-foot space-y-2 border-t border-line px-4 pt-3"
          onSubmit={(event) => {
            event.preventDefault();
            void send(draft);
          }}
        >
          {resumed && !chat.fresh && lastAt && !pending && (
            <div className="flex items-center gap-2 rounded-xl bg-stone-soft py-0.5 pr-0.5 pl-3 text-sm text-muted">
              <output className="min-w-0 flex-1 truncate">
                Resumed · last message {ago(lastAt, new Date())}
              </output>
              <button
                type="button"
                onClick={() => openChat(null)}
                className="inline-flex min-h-9 shrink-0 items-center gap-1 rounded-xl bg-card px-3 text-sm font-semibold text-ink ring-1 ring-edge"
              >
                <Icon d={PLUS} className="size-3.5" />
                New chat
              </button>
            </div>
          )}
          {starter && (
            <div className="flex items-center gap-2 rounded-2xl bg-plum-soft py-1 pr-1 pl-3 text-sm text-plum">
              <output className="min-w-0 flex-1 py-1.5 font-semibold">
                {STARTS[starter].running}
                <span className="font-normal text-muted"> · nothing is saved until you apply</span>
              </output>
              <button
                type="button"
                onClick={endStarter}
                className="inline-flex min-h-11 shrink-0 items-center rounded-xl px-3 font-semibold [@media(hover:hover)]:hover:bg-card"
              >
                End
              </button>
            </div>
          )}
          {failure && (
            <div
              role="alert"
              className="flex items-center gap-2 rounded-2xl bg-danger-soft py-1 pr-1 pl-3 text-sm text-danger"
            >
              <span className="min-w-0 flex-1 py-1.5">
                {failure.message}
                {draft.trim() !== failure.text && (
                  <span className="block text-xs">“{failure.text}”</span>
                )}
              </span>
              <button
                type="button"
                onClick={() => void send(failure.text)}
                disabled={pending !== null}
                className="inline-flex min-h-11 shrink-0 items-center rounded-2xl px-3 font-semibold [@media(hover:hover)]:hover:bg-danger/10"
              >
                Send again
              </button>
            </div>
          )}
          {photoError && (
            <p role="alert" className="px-1 text-sm text-danger">
              {photoError}
            </p>
          )}
          {photos.length > 0 && (
            <AttachedPhotos
              photos={photos}
              carried={carried && open !== null}
              onRemove={removePhoto}
              disabled={pending !== null}
            />
          )}
          {dictation.listening && (
            <output className="flex items-center gap-2 rounded-xl bg-plum-soft px-3 py-1.5 text-sm font-semibold text-plum">
              <span className="size-2 animate-pulse rounded-full bg-plum" aria-hidden="true" />
              Listening… pause or tap the mic to stop
            </output>
          )}
          <div className="flex items-end gap-2">
            <PhotoButton onPhotos={(files) => void attach(files)} disabled={pending !== null} />
            <textarea
              ref={(el) => {
                input.current = el;
                if (el) resize(el);
              }}
              aria-label={`Message ${AGENT_NAME}`}
              rows={1}
              maxLength={4000}
              enterKeyHint="send"
              value={draft}
              placeholder={`Tell ${AGENT_NAME} what happened, or ask…`}
              onChange={(event) => {
                setDraft(event.target.value);
                resize(event.target);
              }}
              onKeyDown={(event) => {
                // Enter sends; Shift+Enter starts a new line. Never while an IME is composing.
                if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                  event.preventDefault();
                  void send(draft);
                }
              }}
              className="min-h-11 min-w-0 flex-1 resize-none rounded-2xl border border-edge bg-card px-3 py-2.5 text-base leading-6 placeholder:text-faint focus:border-pine"
            />
            {pending ? (
              <button
                type="button"
                aria-label="Stop"
                onClick={() => void stop()}
                disabled={!pending.agentTurnId}
                className="grid size-11 shrink-0 place-items-center rounded-2xl bg-ink text-white disabled:opacity-60"
              >
                <svg viewBox="0 0 24 24" aria-hidden="true" className="size-5">
                  <rect x="7" y="7" width="10" height="10" rx="1.5" fill="currentColor" />
                </svg>
              </button>
            ) : (
              <>
                {dictation.available && (
                  <button
                    type="button"
                    aria-label={dictation.listening ? "Stop dictating" : "Dictate"}
                    aria-pressed={dictation.listening}
                    onClick={dictation.toggle}
                    className="grid size-11 shrink-0 place-items-center rounded-2xl border border-edge bg-card text-muted aria-pressed:border-plum aria-pressed:bg-plum aria-pressed:text-white"
                  >
                    <Icon d={MIC} />
                  </button>
                )}
                <button
                  type="submit"
                  aria-label="Send"
                  disabled={!draft.trim() && photos.length === 0}
                  className="grid size-11 shrink-0 place-items-center rounded-2xl bg-pine text-white disabled:opacity-50 [@media(hover:hover)]:hover:bg-pine-strong"
                >
                  <Icon d={SEND} />
                </button>
              </>
            )}
          </div>
        </form>
      )}
    </div>
  );

  return createPortal(
    // biome-ignore lint/a11y/useKeyWithClickEvents: a click on the backdrop closes; Escape closes through onCancel.
    <dialog
      ref={dialog}
      // Its name stays Koach's; the chat's title is its heading.
      aria-label={AGENT_NAME}
      tabIndex={-1}
      data-docked={wide ? "" : undefined}
      className="conversation-sheet"
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClick={(event) => {
        if (event.target === dialog.current) onClose();
      }}
    >
      <div className="flex h-full">
        {wide ? (
          <>
            {listPane(true)}
            {chatPane}
          </>
        ) : view === "list" ? (
          <div className="flex h-full min-w-0 flex-1 flex-col">{listPane(false)}</div>
        ) : (
          chatPane
        )}
      </div>
    </dialog>,
    document.body,
  );
}
