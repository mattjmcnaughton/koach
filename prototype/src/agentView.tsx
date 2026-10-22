// The conversation with the agent: what was asked, what it looked at, which
// tools it used, and what it recorded or proposed.
import { Fragment, useEffect, useRef, useState } from "react";
import { answerQuestion, conversePhoto, converse, starters } from "./agent";
import { useApp } from "./context";
import { type ToolCall, type Turn, addDays, entryTitle, shortDate } from "./domain";
import { ProposalCard } from "./plans";
import { undoBlocker } from "./proposals";
import { entryIcon } from "./sheets";
import { ClarifyingQuestion, Icon, KindBadge, Sheet } from "./ui";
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
 * rest replaced by this entry. No proposal. Once tapped it reads back, with Undo.
 */
function RestOffer({ restId, entryId }: { restId: string; entryId: string }) {
  const { state, dispatch, toast } = useApp();
  const rest = state.plans.find((p) => p.id === restId);
  const link = "font-semibold text-pine-strong hover:underline";
  if (!rest) return null;
  if (rest.outcome?.kind === "replaced" && rest.outcome.entryId === entryId)
    return (
      <p className="text-xs text-muted">
        Planned rest marked replaced<span className="text-faint"> · </span>
        <button
          type="button"
          className={link}
          onClick={() => {
            dispatch({ type: "clearOutcome", planId: rest.id });
            toast({ message: "Undone: planned rest is unrecorded again" });
          }}
        >
          Undo
        </button>
      </p>
    );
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

/** What the agent recorded: a light row with Edit and Undo as text links. */
function RecordRow({ call }: { call: Extract<ToolCall, { tool: "record_entry" }> }) {
  const { state, dispatch, open, toast } = useApp();
  const entry = state.entries.find((e) => e.id === call.entryId);
  const plan = call.planId ? state.plans.find((p) => p.id === call.planId && p.outcome?.entryId === call.entryId) : undefined;
  if (!entry) return <p className="text-xs text-faint line-through">Recorded {call.summary}</p>;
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
            className="font-semibold text-pine-strong hover:underline"
            onClick={() => {
              if (plan) dispatch({ type: "clearOutcome", planId: plan.id });
              // An updated day total goes back to what it was before.
              else if (call.replaced) dispatch({ type: "saveEntry", id: entry.id, entry: call.replaced });
              else dispatch({ type: "deleteEntry", id: entry.id });
              toast({ message: `Undone: ${entryTitle(entry)} removed${plan ? `, and ${plan.title} is unrecorded again` : ""}` });
            }}
          >
            Undo
          </button>
        </p>
        {call.restId && <RestOffer restId={call.restId} entryId={entry.id} />}
      </div>
    </div>
  );
}

/** A proposal in the conversation: open ones use the compact card; settled ones say what happened. */
function ProposalInline({ proposalId }: { proposalId: string }) {
  const { state, today, dispatch, open, toast } = useApp();
  const p = state.proposals.find((x) => x.id === proposalId);
  if (!p) return null;
  if (p.status === "open")
    return (
      <ul>
        <ProposalCard proposal={p} compact />
      </ul>
    );
  const change = [...state.changes].reverse().find((c) => c.proposalId === p.id);
  const blocker = change ? undoBlocker(state, change) : null;
  const link = "font-semibold text-pine-strong hover:underline";
  return (
    <p className="text-xs text-muted">
      <span className="font-semibold text-ink">{p.title}</span> ·{" "}
      {p.status === "dismissed" ? "Dismissed" : change?.undoneOn ? `Applied, then undone ${shortDate(change.undoneOn)}` : `Applied ${change ? shortDate(change.appliedOn) : ""}`}
      {p.edits.length > 0 && (
        <>
          {" · "}
          <button type="button" className={link} onClick={() => open({ kind: "proposal", proposalId: p.id })}>
            Review
          </button>
        </>
      )}
      {change && !blocker && !change.undoneOn && (
        <>
          {" · "}
          <button
            type="button"
            className={link}
            onClick={() => {
              dispatch({ type: "undoChange", id: change.id, today });
              toast({ message: `Undone: ${change.title}` });
            }}
          >
            Undo
          </button>
        </>
      )}
    </p>
  );
}

function ToolView({ turn, call }: { turn: Turn; call: ToolCall }) {
  const { state, today, dispatch } = useApp();
  switch (call.tool) {
    case "record_entry":
      return <RecordRow call={call} />;
    case "draft_proposal":
      return <ProposalInline proposalId={call.proposalId} />;
    case "ask_clarifying_question":
      return <ClarifyingQuestion question={call.question} options={call.options} answer={call.answer} onAnswer={(i) => answerQuestion(state, today, dispatch, turn.id, call, i)} />;
    default:
      return null;
  }
}

function TurnView({ turn, focused }: { turn: Turn; focused: boolean }) {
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
  const acts = turn.tools?.filter((c) => !c.tool.startsWith("read_")) ?? [];
  const shown = new Set(acts.flatMap((c) => (c.tool === "draft_proposal" ? [c.proposalId] : [])));
  // A connected agent, such as Claude through the MCP server, is named on its turns.
  const name = turn.agent ?? "Koach";
  return (
    <li id={`turn-${turn.id}`} className={`flex gap-2 rounded-2xl ${focused ? "bg-plum-soft/50 p-2 ring-2 ring-plum/30" : ""}`} aria-label={focused ? `${name}'s reasoning` : undefined}>
      {turn.agent ? (
        <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-full bg-ink text-xs font-bold text-cream" aria-hidden="true">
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
        {turn.showProposalId && !shown.has(turn.showProposalId) && <ProposalInline proposalId={turn.showProposalId} />}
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
  return (
    <Sheet title="Koach" onClose={onClose} tall footer={<AgentComposer autoFocus={compose} />}>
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
              <li className="pt-2 text-center text-xs font-semibold tracking-wide text-faint uppercase" aria-hidden="true">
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
  const { state, today, dispatch } = useApp();
  const [text, setText] = useState("");
  const send = (message: string) => {
    if (!message.trim()) return;
    converse(state, today, dispatch, message.trim());
    setText("");
  };
  return (
    <div className="w-full min-w-0 space-y-2">
      <div className="-mx-1 flex gap-1.5 overflow-x-auto px-1 pb-0.5" role="group" aria-label="Starter requests">
        {starters(state, today).map((s) => (
          <button key={s} type="button" className="min-h-8 shrink-0 rounded-full border border-plum-soft bg-card px-3 text-xs font-semibold text-plum hover:bg-plum-soft" onClick={() => send(s)}>
            {s}
          </button>
        ))}
      </div>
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
          className="min-h-11 min-w-0 flex-1 rounded-2xl border border-line-strong bg-card px-3 text-base placeholder:text-faint focus:border-pine"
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
