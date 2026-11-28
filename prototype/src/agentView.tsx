// The conversation with the agent: what was asked, what it looked at, which
// tools it used, and what it recorded or offered. Offers live only here, each
// under the reply that explains it.
import { Fragment, useEffect, useRef, useState } from "react";
import { answerQuestion, conversePhoto, converse, starters } from "./agent";
import { useApp } from "./context";
import { type Offer, type ToolCall, type Turn, addDays, agentModeLabel, dayMonthShort, entryTitle, shortDate } from "./domain";
import { entryIcon } from "./sheets";
import { Button, ClarifyingQuestion, FailureNote, Icon, KindBadge, Pill, Sheet } from "./ui";
import { entryDetail } from "./views";


function Details({ call }: { call: ToolCall }) {
  const input = "input" in call ? Object.entries(call.input) : [];
  return (
    <div className="space-y-1 text-xs">
      <p className="font-mono text-faint">{call.tool}</p>
      {input.length > 0 && (
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5">
          {input.map(([k, v]) => (
            <Fragment key={k}>
              <dt className="text-muted">{k}</dt>
              <dd className="font-medium">{v}</dd>
            </Fragment>
          ))}
        </dl>
      )}
      {"read" in call && (
        <ul className="space-y-0.5 text-muted">
          {call.read.map((line) => (
            <li key={line}>· {line}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** Everything the agent read in one turn, as a single quiet line. Details on tap. */
function ReadLine({ calls }: { calls: ToolCall[] }) {
  const [expanded, setExpanded] = useState(false);
  if (calls.length === 0) return null;
  return (
    <div>
      <button type="button" aria-expanded={expanded} onClick={() => setExpanded(!expanded)} className="flex items-start gap-1 text-left text-xs text-faint hover:text-muted">
        <span>Looked at {calls.map((c) => ("summary" in c ? c.summary : "")).join(", ")}</span>
        <Icon name="right" className={`mt-px size-3.5 shrink-0 transition-transform ${expanded ? "rotate-90" : ""}`} />
      </button>
      {expanded && (
        <div className="mt-1.5 space-y-2 border-l-2 border-line pl-3">
          {calls.map((c, i) => (
            <Details key={i} call={c} />
          ))}
        </div>
      )}
    </div>
  );
}

/**
 * Training recorded on a date with planned rest: one tap, by the person, marks the
 * rest replaced by this entry. It is not an agent's offer. Once tapped it reads back; the
 * outcome is changed like any other, from the plan item.
 */
function RestOffer({ restId, entryId }: { restId: string; entryId: string }) {
  const { state, dispatch } = useApp();
  const rest = state.plans.find((p) => p.id === restId);
  const link = "font-semibold text-pine-strong hover:underline";
  if (!rest) return null;
  if (rest.outcome?.kind === "replaced" && rest.outcome.entryId === entryId)
    return <p className="text-xs text-muted">Planned rest marked replaced</p>;
  if (rest.outcome) return null;
  return (
    <p className="text-xs text-muted">
      Planned rest: mark as replaced?<span className="text-faint"> · </span>
      <button type="button" className={link} onClick={() => dispatch({ type: "recordOutcome", planId: rest.id, kind: "replaced", entryId })}>
        Mark replaced
      </button>
    </p>
  );
}

/** What the agent recorded: a light row with Edit and Delete as text links. Delete soft-deletes the entry. */
function RecordRow({ call }: { call: Extract<ToolCall, { tool: "record_entry" }> }) {
  const { state, dispatch, open, toast } = useApp();
  const [confirming, setConfirming] = useState(false);
  const entry = state.entries.find((e) => e.id === call.entryId);
  // A plan item this entry fulfilled becomes unrecorded again when it's deleted.
  const plan = state.plans.find((p) => p.outcome?.entryId === call.entryId);
  if (!entry)
    return (
      <p className="text-xs text-faint">
        <span className="line-through">Recorded {call.summary}</span> · Deleted
      </p>
    );
  return (
    <div className="flex items-start gap-2.5 py-0.5">
      <KindBadge icon={entryIcon(entry)} small />
      <div className="min-w-0 flex-1 text-sm">
        <p>
          <span className="text-muted">Recorded</span> <span className="font-semibold">{entryTitle(entry)}</span>
        </p>
        <p className="text-xs text-muted">
          {entryDetail(entry)}
          <span className="text-faint"> · </span>
          <button type="button" className="font-semibold text-pine-strong hover:underline" onClick={() => open({ kind: "entry", date: entry.date, entryId: entry.id })}>
            Edit
          </button>
          <span className="text-faint"> · </span>
          <button
            type="button"
            className="font-semibold text-danger hover:underline"
            onClick={() => {
              if (!confirming) return setConfirming(true);
              dispatch({ type: "deleteEntry", id: entry.id });
              toast({ message: `Deleted ${entryTitle(entry)}${plan ? `; ${plan.title} is unrecorded again` : ""}` });
            }}
          >
            {confirming ? "Yes, delete" : "Delete"}
          </button>
        </p>
        {call.restId && <RestOffer restId={call.restId} entryId={entry.id} />}
      </div>
    </div>
  );
}

/** A goal value the agent recorded at the person's request: a light row, changed from the goal on Season. */
function GoalValueRow({ call }: { call: Extract<ToolCall, { tool: "record_goal_value" }> }) {
  const { state, open } = useApp();
  const goal = state.seasons.flatMap((s) => s.goals).find((g) => g.id === call.goalId);
  const value = goal?.values.find((v) => v.on === call.on);
  if (!goal || !value)
    return (
      <p className="text-xs text-faint">
        <span className="line-through">Recorded {call.summary}</span> · Deleted
      </p>
    );
  return (
    <div className="flex items-start gap-2.5 py-0.5">
      <KindBadge icon="season" small />
      <div className="min-w-0 flex-1 text-sm">
        <p>
          <span className="text-muted">Recorded</span>{" "}
          <span className="font-semibold">
            {value.value.toLocaleString()} {goal.reads.from === "goalValues" ? goal.reads.unit : ""}
          </span>
        </p>
        <p className="text-xs text-muted">
          {goal.title}
          <span className="text-faint"> · </span>
          <button type="button" className="font-semibold text-pine-strong hover:underline" onClick={() => open({ kind: "goalValue", goalId: goal.id, on: value.on })}>
            Edit
          </button>
        </p>
      </div>
    </div>
  );
}

/** How many of a summary card's lines show before "Show all". */
const LINES_SHOWN = 8;

/**
 * An offer at its turn in the conversation. One write is a card that says what
 * it changes, with Yes and Not now. Several are a summary card: a title, one
 * plain line per write, what it touches, and Apply and Not now. Once settled it
 * reads back: applied with its date, not now, or refused with the line that failed.
 */
function OfferCard({ offer }: { offer: Offer }) {
  const { today, dispatch } = useApp();
  const single = offer.writes.length === 1;
  const open = offer.status === "open";
  // An open offer shows every line; a settled summary keeps them a tap away.
  const [expanded, setExpanded] = useState(false);
  const lines = offer.writes.map((w) => w.line);
  const shown = open ? (expanded ? lines : lines.slice(0, LINES_SHOWN)) : expanded ? lines : [];
  return (
    <div className={`rounded-2xl border p-3 ${open ? "border-plum/30 bg-card" : "border-line bg-cream/60"}`} role="group" aria-label={`Offer: ${single ? lines[0] : offer.title}`}>
      {single ? (
        <p className={`text-sm ${open ? "font-semibold" : "text-muted"}`}>{lines[0]}</p>
      ) : (
        <>
          <p className={`text-sm font-semibold ${open ? "" : "text-muted"}`}>{offer.title}</p>
          {shown.length > 0 && (
            <ul className="mt-1.5 space-y-1 text-xs text-ink">
              {shown.map((line) => (
                <li key={line} className="flex gap-2">
                  <span className="mt-[7px] size-1 shrink-0 rounded-full bg-plum/60" aria-hidden="true" />
                  <span>{line}</span>
                </li>
              ))}
            </ul>
          )}
          <p className="mt-1.5 flex flex-wrap items-center gap-x-1.5 text-xs">
            <span className={`font-semibold ${open ? "text-plum" : "text-muted"}`}>{offer.count}</span>
            {(open ? lines.length > LINES_SHOWN : true) && (
              <button type="button" className="tap-44 font-semibold text-pine-strong hover:underline" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
                {expanded ? "Hide the lines" : `Show all ${lines.length} lines`}
              </button>
            )}
          </p>
          {open && <p className="mt-0.5 text-xs text-muted">Nothing changes until you apply.</p>}
        </>
      )}
      {open && (
        <div className="mt-2.5 flex gap-2">
          <Button variant="primary" className="min-w-20" onClick={() => dispatch({ type: "applyOffer", id: offer.id, today })}>
            {single ? "Yes" : "Apply"}
          </Button>
          <Button onClick={() => dispatch({ type: "declineOffer", id: offer.id })}>Not now</Button>
        </div>
      )}
      {offer.status === "applied" && (
        <p className="mt-1.5 flex items-center gap-1 text-xs font-semibold text-pine-strong">
          <Icon name="check" className="size-3.5" /> Applied {offer.appliedOn ? dayMonthShort(offer.appliedOn) : ""}
        </p>
      )}
      {offer.status === "notNow" && <p className="mt-1.5 text-xs font-semibold text-muted">Not now</p>}
      {offer.status === "failed" && offer.failure && (
        <div className="mt-2">
          <FailureNote>
            Nothing was applied. “{offer.failure.line}” was refused. {offer.failure.why} Ask again for a fresh offer.
          </FailureNote>
        </div>
      )}
    </div>
  );
}

/** What the agent recorded or asked, above its words. Offers come after them, under the reply that explains them. */
function ToolView({ turn, call }: { turn: Turn; call: ToolCall }) {
  const { state, today, dispatch } = useApp();
  switch (call.tool) {
    case "record_entry":
      return <RecordRow call={call} />;
    case "record_goal_value":
      return <GoalValueRow call={call} />;
    case "ask_clarifying_question":
      return <ClarifyingQuestion question={call.question} options={call.options} answer={call.answer} onAnswer={(i) => answerQuestion(state, today, dispatch, turn.id, call, i)} />;
    default:
      return null;
  }
}

function TurnView({ turn, focused }: { turn: Turn; focused: boolean }) {
  const { state } = useApp();
  if (turn.from === "you")
    return (
      <li id={`turn-${turn.id}`} className="flex flex-col items-end gap-1">
        {turn.photo && (
          <span className="inline-flex items-center gap-1.5 rounded-2xl rounded-br-md bg-pine-soft px-3 py-2 text-sm font-semibold text-pine-strong">
            <Icon name="camera" className="size-4" /> Photo
          </span>
        )}
        {turn.text && <p className="max-w-[85%] rounded-2xl rounded-br-md bg-pine px-3.5 py-2 text-sm whitespace-pre-line text-white">{turn.text}</p>}
      </li>
    );
  const reads = turn.tools?.filter((c) => c.tool.startsWith("read_")) ?? [];
  const acts = turn.tools?.filter((c) => !c.tool.startsWith("read_") && c.tool !== "offer_changes") ?? [];
  const offers = (turn.tools ?? []).flatMap((c) => (c.tool === "offer_changes" ? state.offers.filter((o) => o.id === c.offerId) : []));
  // An external agent, such as Claude through the MCP server, is named on its turns; the built-in agent's turns read "Koach".
  const name = turn.agent ?? "Koach";
  return (
    <li id={`turn-${turn.id}`} className={`flex gap-2 rounded-2xl ${focused ? "bg-plum-soft/50 p-2 ring-2 ring-plum/30" : ""}`} aria-label={focused ? `${name}'s offer` : undefined}>
      {turn.agent ? (
        <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-full bg-ink text-xs font-semibold text-cream" aria-hidden="true">
          {name.charAt(0)}
        </span>
      ) : (
        <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-full bg-plum text-white" aria-hidden="true">
          <Icon name="spark" className="size-4" />
        </span>
      )}
      <div className="min-w-0 flex-1 space-y-2">
        <p className="text-xs text-faint">
          {name} · {turn.time}
        </p>
        <ReadLine calls={reads} />
        {acts.map((c, i) => (
          <ToolView key={i} turn={turn} call={c} />
        ))}
        {turn.text && <p className="text-sm leading-relaxed whitespace-pre-line">{turn.text}</p>}
        {offers.map((o) => (
          <OfferCard key={o.id} offer={o} />
        ))}
      </div>
    </li>
  );
}

function dayLabel(date: string, today: string): string {
  if (date === today) return "Today";
  if (date === addDays(today, -1)) return "Yesterday";
  return shortDate(date);
}

/** The conversation as a tall sheet over any screen, with the composer at its foot. */
export function ConversationSheet({ focusId, compose = false, onClose }: { focusId?: string; compose?: boolean; onClose: () => void }) {
  const { state } = useApp();
  // The agent mode sits beside the title: what agents may write here, set in You.
  const mode = (
    <Pill tone={state.agentMode === "applyDirectly" ? "stone" : "plum"}>
      <span className="sr-only">Agent mode: </span>
      {agentModeLabel(state.agentMode)}
    </Pill>
  );
  return (
    <Sheet title="Koach" note={mode} onClose={onClose} tall footer={<AgentComposer autoFocus={compose} />}>
      <Conversation focusId={focusId} />
    </Sheet>
  );
}

function Conversation({ focusId }: { focusId?: string }) {
  const { state, today } = useApp();
  const turns = state.conversation;
  const count = turns.length;
  const last = useRef<number | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (last.current === count) return;
    const initial = last.current === null;
    last.current = count;
    const el = initial && focusId ? document.getElementById(`turn-${focusId}`) : null;
    if (el) el.scrollIntoView({ block: "center" });
    else endRef.current?.scrollIntoView({ block: "end" });
  }, [count, focusId]);
  return (
    <div className="space-y-3">
      <ol className="space-y-3" aria-label="Conversation with Koach">
        {turns.map((turn, i) => (
          <Fragment key={turn.id}>
            {(i === 0 || turns[i - 1].date !== turn.date) && (
              <li className="pt-2 text-center text-xs font-semibold text-muted" aria-hidden="true">
                {dayLabel(turn.date, today)}
              </li>
            )}
            <TurnView turn={turn} focused={turn.id === focusId} />
          </Fragment>
        ))}
      </ol>
      <div ref={endRef} />
    </div>
  );
}

/** Attach a photo of a meal. Speaking goes through the keyboard's own dictation. */
export function PhotoButton({ onPhoto, primary = false }: { onPhoto: () => void; primary?: boolean }) {
  const style = primary ? "bg-pine text-white hover:bg-pine-strong" : "border border-line-strong bg-card text-pine-strong hover:border-pine";
  return (
    <label className={`grid size-11 shrink-0 cursor-pointer place-items-center rounded-2xl ${style}`}>
      <Icon name="camera" className="size-5" />
      <span className="sr-only">Add a photo of a meal</span>
      <input
        type="file"
        accept="image/*"
        className="sr-only"
        onChange={(e) => {
          if (e.target.files?.length) onPhoto();
          e.target.value = "";
        }}
      />
    </label>
  );
}

/** The message box and starter requests, at the foot of the conversation. */
function AgentComposer({ autoFocus }: { autoFocus: boolean }) {
  const { state, today, dispatch, failNext, setFailNext } = useApp();
  const [text, setText] = useState("");
  const [failed, setFailed] = useState(false);
  const send = (message: string) => {
    if (!message.trim()) return;
    // A request that fails changes nothing and keeps what was typed, ready to send again.
    if (failNext) {
      setFailNext(false);
      setText(message.trim());
      return setFailed(true);
    }
    setFailed(false);
    converse(state, today, dispatch, message.trim());
    setText("");
  };
  return (
    <div className="w-full min-w-0 space-y-2">
      <div className="-mx-1 flex gap-1.5 overflow-x-auto px-1 pb-0.5" role="group" aria-label="Starter requests">
        {starters(state, today).map((s) => (
          <button key={s} type="button" className="tap-44 min-h-9 shrink-0 rounded-full border border-plum-soft bg-card px-3 text-xs font-semibold text-plum hover:bg-plum-soft" onClick={() => send(s)}>
            {s}
          </button>
        ))}
      </div>
      {failed && (
        <FailureNote
          action={
            <Button variant="danger" className="shrink-0 px-3" onClick={() => send(text)}>
              Send again
            </Button>
          }
        >
          That didn't reach Koach. What you typed is still here.
        </FailureNote>
      )}
      <form
        className="flex items-center gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          send(text);
        }}
      >
        <PhotoButton
          onPhoto={() => {
            conversePhoto(state, today, dispatch, text);
            setText("");
          }}
        />
        <input
          aria-label="Message Koach"
          // biome-ignore lint/a11y/noAutofocus: opened from the Tell Koach bar to type straight away
          autoFocus={autoFocus}
          data-autofocus={autoFocus || undefined}
          className="min-h-11 min-w-0 flex-1 rounded-2xl border border-edge bg-card px-3 text-base placeholder:text-faint focus:border-pine"
          placeholder="Tell Koach what happened, or ask…"
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <button type="submit" aria-label="Send" disabled={!text.trim()} className="grid size-11 shrink-0 place-items-center rounded-2xl bg-pine text-white hover:bg-pine-strong disabled:opacity-50">
          <Icon name="send" className="size-5" />
        </button>
      </form>
    </div>
  );
}
