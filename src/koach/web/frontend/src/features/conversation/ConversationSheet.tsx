import type { ConversationFocus } from "@/components/TellKoach";
import type { Units } from "@/features/log/measurements";
import { todayIn } from "@/features/log/measurements";
import { apiFetch } from "@/lib/api";
import { useQuery } from "@tanstack/react-query";
import { Fragment, useEffect, useLayoutEffect, useRef } from "react";
import { createPortal } from "react-dom";
import { AttachedPhoto, PhotoButton } from "./PhotoButton";
import { AgentTurn, PersonBubble } from "./TurnItem";
import {
  AGENT_ID,
  AGENT_NAME,
  STARTS,
  agentModeLabels,
  answers,
  asksQuestion,
  dayLabel,
  isExternal,
  localParts,
} from "./conversation";
import "./conversation.css";
import { draftingOffer } from "./offers/offers";
import type { useTellKoach } from "./useTellKoach";
import { useConversation } from "./useTellKoach";

type TellKoach = ReturnType<typeof useTellKoach>;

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

/** The conversation as a tall sheet over any screen, with the composer at its foot (UI-9). */
export function ConversationSheet({
  tell,
  units,
  timeZone,
  focus,
  onClose,
}: {
  tell: TellKoach;
  units: Units;
  timeZone: string;
  /** The Turn to open at, ringed: Today's offer line opens the newest open offer's (UI-2). */
  focus?: ConversationFocus | null;
  onClose: () => void;
}) {
  const {
    pending,
    failure,
    draft,
    setDraft,
    send,
    photo,
    photoError,
    carried,
    attach,
    removePhoto,
    starter,
    begin,
    endStarter,
  } = tell;
  const conversation = useConversation(pending !== null);
  const dialog = useRef<HTMLDialogElement>(null);
  const log = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  // Follow the newest words unless the person has scrolled up to read.
  const follow = useRef(true);
  const toEnd = () => {
    const el = log.current;
    if (el && follow.current) el.scrollTop = el.scrollHeight;
  };
  useVisualViewport(dialog, toEnd);

  // biome-ignore lint/correctness/useExhaustiveDependencies: on opening only.
  useLayoutEffect(() => {
    const el = dialog.current;
    const opener = document.activeElement as HTMLElement | null;
    if (el && !el.open) el.showModal();
    // Opened from the bar to type: straight into the box, with the phone's keyboard.
    // Opened at an offer, the keyboard stays down so the offer is in view.
    if (focus) el?.focus();
    else input.current?.focus();
    return () => {
      if (opener?.isConnected) opener.focus();
    };
  }, []);

  const focusTurnId = focus?.turnId ?? null;
  const latest = conversation.data?.turns;
  // A focused Turn older than the latest Turns: read the few up to its offer.
  const missing = !!focus && !!latest && !latest.some((t) => t.id === focus.turnId);
  const earlier = useQuery({
    queryKey: ["conversation", "at", focusTurnId],
    enabled: missing,
    queryFn: () =>
      apiFetch("/api/conversation", {
        query: {
          // Its Turn started before the offer was drafted, so it is the newest of these.
          before: focus?.at ?? "",
          limit: "6",
        },
      }),
  });

  // Opened at a Turn: centre it once it is on screen, and stop following the end.
  const centred = useRef(false);
  // biome-ignore lint/correctness/useExhaustiveDependencies: centre once the Turn renders.
  useLayoutEffect(() => {
    if (!focusTurnId || centred.current) return;
    const turn = document.getElementById(`turn-${focusTurnId}`);
    if (!turn) return;
    centred.current = true;
    follow.current = false;
    turn.scrollIntoView({ block: "center" });
  }, [conversation.data, earlier.data]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: follow whenever the log changes.
  useLayoutEffect(toEnd, [conversation.data, pending]);

  const loaded = latest ?? [];
  const before = missing
    ? (earlier.data?.turns ?? []).filter((t) => !loaded.some((l) => l.id === t.id))
    : [];
  const turns = [...before, ...loaded];
  const mode = conversation.data?.agent_mode;
  const today = todayIn(timeZone);
  const shown = pending
    ? turns.filter((t) => t.id !== pending.id && t.reply_to !== pending.id)
    : turns;
  const answered = answers(shown);
  // Only the newest reply's question takes a tap, and not while one is on its way.
  const last = shown[shown.length - 1];
  const open =
    !pending && last?.author === "agent" && asksQuestion(last.tool_calls) ? last.id : null;
  const resize = (el: HTMLTextAreaElement) => {
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  };

  return createPortal(
    // biome-ignore lint/a11y/useKeyWithClickEvents: a click on the backdrop closes; Escape closes through onCancel.
    <dialog
      ref={dialog}
      aria-labelledby="conversation-title"
      tabIndex={-1}
      className="conversation-sheet"
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClick={(event) => {
        if (event.target === dialog.current) onClose();
      }}
    >
      <div className="flex h-full flex-col">
        <header className="flex items-center gap-3 border-b border-line py-2 pr-2 pl-5">
          <h2 id="conversation-title" className="font-display text-xl font-semibold">
            {AGENT_NAME}
          </h2>
          {mode && (
            <span
              className={`rounded-full px-2.5 py-0.5 text-2xs font-semibold ${
                mode === "apply_directly" ? "bg-stone-soft text-muted" : "bg-plum-soft text-plum"
              }`}
            >
              <span className="sr-only">Agent mode: </span>
              {agentModeLabels[mode]}
            </span>
          )}
          <button
            type="button"
            aria-label="Close"
            onClick={onClose}
            className="ml-auto inline-flex size-11 items-center justify-center rounded-full text-muted [@media(hover:hover)]:hover:bg-cream"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true" className="size-5" fill="none">
              <path
                d="M6 6l12 12M18 6L6 18"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
              />
            </svg>
          </button>
        </header>

        <div
          ref={log}
          className="min-h-0 flex-1 overflow-y-auto px-5 py-3"
          onScroll={(event) => {
            const el = event.currentTarget;
            follow.current = el.scrollHeight - el.clientHeight - el.scrollTop < 48;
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
          ) : !conversation.data ? (
            <p className="text-sm text-muted">Loading the conversation…</p>
          ) : shown.length === 0 && !pending ? (
            <div className="space-y-3">
              <p className="text-sm text-muted">
                Tell {AGENT_NAME} what you ate, how you slept or how training went.
              </p>
              {/* Q12 default: the interview starts here while the conversation is empty. */}
              <button
                type="button"
                onClick={() => begin("interview_instructions", STARTS.interview_instructions.text)}
                className="inline-flex min-h-11 items-center gap-2 rounded-full border border-plum/30 bg-plum-soft px-4 text-sm font-semibold text-plum [@media(hover:hover)]:hover:border-plum"
              >
                <span className="size-1.5 rounded-full bg-plum" aria-hidden="true" />
                Interview me for my Instructions
              </button>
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
                      turn.id === focusTurnId
                        ? `${turn.agent_name ?? AGENT_NAME}'s offer`
                        : undefined
                    }
                    className={
                      turn.id === focusTurnId
                        ? "rounded-2xl bg-plum-soft/50 p-2 ring-2 ring-plum/30"
                        : undefined
                    }
                  >
                    {turn.author === "person" ? (
                      <PersonBubble text={turn.text} photo={turn.photo_sent} />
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
            {pending && (
              <>
                <li data-turn="person">
                  <PersonBubble text={pending.text || null} photo={pending.photo} />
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
                    offer={
                      pending.drafted && pending.agentTurnId
                        ? draftingOffer(pending.drafted, pending.agentTurnId, AGENT_ID)
                        : null
                    }
                  />
                  {pending.phase === "recovering" && (
                    <output className="mt-1 block pl-9 text-xs text-muted">
                      The connection dropped. {AGENT_NAME} is still answering; checking for the
                      reply…
                    </output>
                  )}
                </li>
              </>
            )}
          </ol>
        </div>

        <form
          className="conversation-foot space-y-2 border-t border-line px-4 pt-3"
          onSubmit={(event) => {
            event.preventDefault();
            void send(draft);
          }}
        >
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
          {photo && (
            <AttachedPhoto
              photo={photo}
              carried={carried && open !== null}
              onRemove={removePhoto}
              disabled={pending !== null}
            />
          )}
          <div className="flex items-end gap-2">
            <PhotoButton onPhoto={(file) => void attach(file)} disabled={pending !== null} />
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
            <button
              type="submit"
              aria-label="Send"
              disabled={(!draft.trim() && !photo) || pending !== null}
              className="grid size-11 shrink-0 place-items-center rounded-2xl bg-pine text-white disabled:opacity-50 [@media(hover:hover)]:hover:bg-pine-strong"
            >
              <svg viewBox="0 0 24 24" aria-hidden="true" className="size-5" fill="none">
                <path
                  d="M5 12h13M13 6l6 6-6 6"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </button>
          </div>
        </form>
      </div>
    </dialog>,
    document.body,
  );
}
