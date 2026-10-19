// The conversation with the agent: what was asked, what it looked at, which
// tools it used, and what it recorded or proposed.
import { Fragment, type ReactNode, useEffect, useRef, useState } from "react";
import { AGENT_TOOLS, answerQuestion, converse, starters } from "./agent";
import { useApp } from "./context";
import { type ToolCall, type Turn, addDays, entryTitle, shortDate } from "./domain";
import { ProposalCard } from "./plans";
import { editSummary, proposalScale, undoBlocker } from "./proposals";
import { entryIcon } from "./sheets";
import { Button, ClarifyingQuestion, Icon, type IconName, Sheet, SourceBadge } from "./ui";
import { entryDetail } from "./views";

const READ_ICONS: Record<string, IconName> = { read_log: "log", read_plans: "week", read_season: "season", read_profile: "you" };

function Details({ call }: { call: ToolCall }) {
  const input = "input" in call ? Object.entries(call.input) : [];
  return (
    <div className="space-y-2 border-t border-line px-3 py-2 text-xs">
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
      {call.tool.startsWith("read_") && "read" in call && (
        <div>
          <p className="font-semibold text-muted">What it read</p>
          <ul className="mt-0.5 space-y-0.5">
            {call.read.map((line) => (
              <li key={line}>· {line}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function ToolShell({ icon, verb, summary, call, children }: { icon: IconName; verb: string; summary: string; call: ToolCall; children?: ReactNode }) {
  const [expanded, setExpanded] = useState(false);
  return (
    <div className="overflow-hidden rounded-2xl border border-line bg-card">
      <button type="button" aria-expanded={expanded} onClick={() => setExpanded(!expanded)} className="flex w-full items-center gap-2 px-3 py-2 text-left hover:bg-cream">
        <span className="grid size-7 shrink-0 place-items-center rounded-lg bg-plum-soft text-plum">
          <Icon name={icon} className="size-4" />
        </span>
        <span className="min-w-0 flex-1 text-sm">
          <span className="font-semibold text-plum">{verb}</span> <span className="text-ink">· {summary}</span>
        </span>
        <Icon name="down" className={`size-4 shrink-0 text-faint transition-transform ${expanded ? "rotate-180" : ""}`} />
      </button>
      {children}
      {expanded && <Details call={call} />}
    </div>
  );
}

function RecordCard({ call }: { call: Extract<ToolCall, { tool: "record_entry" }> }) {
  const { state, dispatch, open, toast } = useApp();
  const entry = state.entries.find((e) => e.id === call.entryId);
  const plan = call.planId ? state.plans.find((p) => p.id === call.planId && p.outcome?.entryId === call.entryId) : undefined;
  return (
    <ToolShell icon={entry ? entryIcon(entry) : "log"} verb={entry ? "Recorded" : "Undone"} summary={entry ? `${entryTitle(entry)}` : call.summary} call={call}>
      {entry ? (
        <div className="px-3 pb-2">
          <p className="text-xs text-muted">{entryDetail(entry) || "In your log"}</p>
          <div className="mt-1.5 flex items-center gap-2">
          <SourceBadge source={entry.source} />
          <span className="flex-1" />
          <Button className="min-h-8 px-3" onClick={() => open({ kind: "entry", date: entry.date, entryId: entry.id })}>
            <Icon name="edit" className="size-3.5" /> Edit
          </Button>
          <Button
            className="min-h-8 px-3"
            onClick={() => {
              if (plan) dispatch({ type: "clearOutcome", planId: plan.id });
              else dispatch({ type: "deleteEntry", id: entry.id });
              toast({ message: `Undone: ${entryTitle(entry)} removed from the log${plan ? `, and ${plan.title} is unrecorded again` : ""}` });
            }}
          >
            <Icon name="undo" className="size-3.5" /> Undo
          </Button>
          </div>
        </div>
      ) : (
        <p className="px-3 pb-2 text-xs text-muted">No longer in your log.</p>
      )}
    </ToolShell>
  );
}

/** A proposal in the conversation: open ones can be previewed and applied; applied ones can be undone. */
function ProposalInline({ proposalId }: { proposalId: string }) {
  const { state, today, dispatch, open, toast } = useApp();
  const p = state.proposals.find((x) => x.id === proposalId);
  if (!p) return null;
  if (p.status === "open")
    return (
      <ul>
        <ProposalCard proposal={p} inChat />
      </ul>
    );
  const change = [...state.changes].reverse().find((c) => c.proposalId === p.id);
  const blocker = change ? undoBlocker(state, change) : null;
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-2xl bg-cream px-3 py-2 text-xs text-muted">
      <span className="min-w-0 flex-1">
        {p.status === "dismissed" ? "Dismissed. Nothing changed." : change?.undoneOn ? `Applied, then undone ${shortDate(change.undoneOn)}.` : `Applied ${change ? shortDate(change.appliedOn) : ""}. It's in the change history.`}
        {blocker && !change?.undoneOn && ` ${blocker}.`}
      </span>
      {p.edits.length > 0 && (
        <Button className="min-h-8 px-3" onClick={() => open({ kind: "proposal", proposalId: p.id })}>
          Review
        </Button>
      )}
      {change && !blocker && (
        <Button
          className="min-h-8 px-3"
          onClick={() => {
            dispatch({ type: "undoChange", id: change.id, today });
            toast({ message: `Undone: ${change.title}` });
          }}
        >
          <Icon name="undo" className="size-3.5" /> Undo
        </Button>
      )}
    </div>
  );
}

function DraftCard({ call }: { call: Extract<ToolCall, { tool: "draft_proposal" }> }) {
  const { state } = useApp();
  const p = state.proposals.find((x) => x.id === call.proposalId);
  if (!p) return null;
  const scale = proposalScale(state, p) ?? (p.edits.length === 1 ? editSummary(state, p.edits[0]) : `${p.edits.length} edits`);
  return (
    <div className="space-y-1.5">
      <ToolShell icon="spark" verb={p.origin === "suggestion" ? "Drafted suggestion" : "Drafted proposal"} summary={scale} call={call} />
      <ProposalInline proposalId={p.id} />
    </div>
  );
}

function ToolView({ turn, call }: { turn: Turn; call: ToolCall }) {
  const { state, today, dispatch } = useApp();
  switch (call.tool) {
    case "record_entry":
      return <RecordCard call={call} />;
    case "draft_proposal":
      return <DraftCard call={call} />;
    case "ask_clarifying_question":
      return <ClarifyingQuestion question={call.question} options={call.options} answer={call.answer} onAnswer={(i) => answerQuestion(state, today, dispatch, turn.id, call, i)} />;
    default:
      return <ToolShell icon={READ_ICONS[call.tool]} verb="Looked at" summary={call.summary} call={call} />;
  }
}

function TurnView({ turn, focused }: { turn: Turn; focused: boolean }) {
  if (turn.from === "you")
    return (
      <li id={`turn-${turn.id}`} className="flex justify-end">
        <p className="max-w-[85%] rounded-2xl rounded-br-md bg-pine px-3.5 py-2 text-sm whitespace-pre-line text-white">{turn.text}</p>
      </li>
    );
  return (
    <li id={`turn-${turn.id}`} className={`flex gap-2 rounded-2xl ${focused ? "bg-plum-soft/50 p-2 ring-2 ring-plum/30" : ""}`} aria-label={focused ? "The agent's reasoning" : undefined}>
      <span className="mt-1 grid size-7 shrink-0 place-items-center rounded-full bg-plum text-white" aria-hidden="true">
        <Icon name="spark" className="size-4" />
      </span>
      <div className="min-w-0 flex-1 space-y-1.5">
        <p className="text-xs text-faint">
          Koach · {turn.time}
          {turn.unprompted && " · noticed this on its own"}
        </p>
        {turn.tools?.map((c, i) => (
          <ToolView key={i} turn={turn} call={c} />
        ))}
        {turn.text && <p className="text-sm leading-relaxed whitespace-pre-line">{turn.text}</p>}
        {turn.showProposalId && <ProposalInline proposalId={turn.showProposalId} />}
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
      <details className="rounded-2xl bg-cream p-3 text-sm">
        <summary className="cursor-pointer font-semibold text-plum">What Koach can do ({AGENT_TOOLS.length} tools)</summary>
        <ul className="mt-2 space-y-1.5">
          {AGENT_TOOLS.map((t) => (
            <li key={t.id}>
              <span className="font-semibold">{t.label}</span> <span className="font-mono text-xs text-faint">{t.id}</span>
              <span className="block text-xs text-muted">{t.description}</span>
            </li>
          ))}
        </ul>
      </details>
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
