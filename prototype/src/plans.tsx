// Programs, proposals (and suggestions), change history and planned-workout editing.
import { useState } from "react";
import { useApp } from "./context";
import { type Change, type PlanItem, type Program, type Proposal, type ProposalOrigin, type Work, addDays, shortDate, summarizeWork, weekStart } from "./domain";
import { targetOn } from "./practices";
import { turnForProposal } from "./agent";
import {
  AGENT_REQUESTS,
  type Ghost,
  draftLaterWeeks,
  draftStartProgram,
  editSummary,
  firstDate,
  isLive,
  liveEdits,
  proposalScale,
  undoBlocker,
} from "./proposals";
import { ErrorText, Notice, type TargetDraft, TargetsEditor, parseAmount, parseTargets, targetDrafts } from "./sheets";
import { Button, Card, Field, Icon, KindBadge, OutcomePill, Pill, Sheet, UnrecordedPill, inputClass } from "./ui";

const ORIGIN_LABELS: Record<ProposalOrigin, string> = {
  suggestion: "Suggested by the agent",
  requested: "Drafted by the agent at your request",
  you: "Drafted by Koach for you to review",
};

const OP_LABELS = { add: "Add", revise: "Revise", remove: "Remove", setTarget: "Target", addEntry: "Log" } as const;
const OP_TONES = { add: "pine", revise: "honey", remove: "stone", setTarget: "sage", addEntry: "sky" } as const;

/** Links a proposal to the conversation where the agent drafted it and explains why. */
export function WhyLink({ proposalId, label = "Why?", before }: { proposalId: string; label?: string; before?: () => void }) {
  const { state, showConversation } = useApp();
  const turn = turnForProposal(state, proposalId);
  if (!turn) return null;
  return (
    <button
      type="button"
      className="font-semibold text-plum underline underline-offset-2 hover:text-ink"
      onClick={() => {
        before?.();
        showConversation(turn.id);
      }}
    >
      {label}
    </button>
  );
}

const hasPlanEdits = (p: Proposal) => p.edits.some((e) => e.op === "add" || e.op === "revise" || e.op === "remove");

function useProposalActions(p: Proposal) {
  const { today, dispatch, toast } = useApp();
  return {
    apply: (value?: number) => {
      dispatch({ type: "applyProposal", id: p.id, today, value });
      // Undo by proposal: the change it creates is found by its proposal ID.
      toast({ message: `Applied: ${p.title}`, action: { label: "Undo", run: () => dispatch({ type: "undoChange", id: p.id, today }) } });
    },
    dismiss: () => {
      dispatch({ type: "dismissProposal", id: p.id });
      toast({ message: "Dismissed. Nothing changed." });
    },
  };
}

/** A proposal on Today or the week: what would change, why, and how much. */
export function ProposalCard({ proposal: p, inChat = false, compact = false }: { proposal: Proposal; inChat?: boolean; compact?: boolean }) {
  const { state, today, open } = useApp();
  const { apply, dismiss } = useProposalActions(p);
  if (compact) return <CompactProposal p={p} />;
  return <FullProposal p={p} inChat={inChat} apply={apply} dismiss={dismiss} state={state} today={today} open={open} />;
}

/** Summary first: title, how much it changes, and Apply. The edits open on Review. */
function CompactProposal({ p }: { p: Proposal }) {
  const { state, open } = useApp();
  const { apply } = useProposalActions(p);
  const live = liveEdits(state, p);
  const count = `${live.length} change${live.length === 1 ? "" : "s"}`;
  return (
    <li className="flex items-center gap-3 rounded-2xl bg-card p-3 shadow-soft">
      <span className="grid size-8 shrink-0 place-items-center rounded-xl bg-plum-soft text-plum">
        <Icon name={p.origin === "you" ? "edit" : "spark"} className="size-4" />
      </span>
      <button type="button" className="min-w-0 flex-1 text-left" onClick={() => open({ kind: "proposal", proposalId: p.id })}>
        <span className="block truncate text-sm font-semibold">{p.title}</span>
        <span className="block text-xs text-muted">
          {count} · <span className="font-semibold text-plum">Review</span>
        </span>
      </button>
      {live.length > 0 && (
        <Button variant="primary" className="min-h-9 shrink-0 px-3" onClick={() => apply()}>
          Apply
        </Button>
      )}
    </li>
  );
}

function FullProposal({
  p,
  inChat,
  apply,
  dismiss,
  state,
  today,
  open,
}: {
  p: Proposal;
  inChat: boolean;
  apply: (value?: number) => void;
  dismiss: () => void;
  state: ReturnType<typeof useApp>["state"];
  today: string;
  open: ReturnType<typeof useApp>["open"];
}) {
  const [adjusting, setAdjusting] = useState(false);
  const target = p.edits.length === 1 && p.edits[0].op === "setTarget" ? p.edits[0] : undefined;
  const [value, setValue] = useState(target ? String(target.value) : "");
  const practice = target ? state.seasons.flatMap((s) => s.goals.flatMap((g) => g.practices)).find((x) => x.id === target.practiceId) : undefined;
  const live = liveEdits(state, p);
  const scale = proposalScale(state, p);
  const planEdits = hasPlanEdits(p);
  return (
    <li className="rounded-2xl border border-plum-soft bg-card p-3">
      <div className="flex items-start gap-3">
        <span className="grid size-8 shrink-0 place-items-center rounded-xl bg-plum-soft text-plum">
          <Icon name={p.origin === "you" ? "edit" : "spark"} className="size-4" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold">{p.title}</p>
          <p className="mt-0.5 text-sm text-muted">{p.rationale}</p>
          {scale && <p className="mt-1 text-xs font-semibold text-plum">This {scale}.</p>}
          {practice && (
            <p className="mt-1 text-xs text-muted">
              {practice.title}: now {targetOn(practice, today)?.toLocaleString() ?? "no target"}
            </p>
          )}
          {!inChat && (
            <p className="mt-1 text-xs text-faint">
              {ORIGIN_LABELS[p.origin]} <WhyLink proposalId={p.id} label={p.origin === "requested" ? "Discuss" : "Why?"} />
            </p>
          )}
        </div>
      </div>
      {adjusting && (
        <div className="mt-2 flex items-center gap-2">
          <label className="text-sm" htmlFor={`adj-${p.id}`}>
            New target
          </label>
          <input id={`adj-${p.id}`} className="min-h-10 w-28 rounded-xl border border-line-strong bg-card px-3" inputMode="numeric" value={value} onChange={(e) => setValue(e.target.value)} />
        </div>
      )}
      {live.length === 0 ? (
        <p className="mt-2 text-xs text-muted">Nothing left to change: everything it touched has been recorded.</p>
      ) : (
        <div className="mt-2 flex flex-wrap gap-1.5">
          <Button
            variant="primary"
            className="min-h-9"
            onClick={() => {
              if (!adjusting) return apply();
              const n = Number(value);
              if (Number.isFinite(n) && n > 0) apply(n);
            }}
          >
            {adjusting ? "Apply adjusted" : "Apply"}
          </Button>
          {target && !adjusting && (
            <Button className="min-h-9" onClick={() => setAdjusting(true)}>
              Adjust
            </Button>
          )}
          {planEdits && (
            <Button className="min-h-9" onClick={() => open({ kind: "proposal", proposalId: p.id })}>
              Review {live.length > 1 ? `${live.length} edits` : "edit"}
            </Button>
          )}
          <Button variant="ghost" className="min-h-9" onClick={dismiss}>
            Dismiss
          </Button>
        </div>
      )}
    </li>
  );
}

export function ProposalSheet({ proposalId, onClose }: { proposalId: string; onClose: () => void }) {
  const { state, showWeek } = useApp();
  const p = state.proposals.find((x) => x.id === proposalId);
  if (!p) return null;
  return <ProposalSheetBody p={p} onClose={onClose} showWeek={showWeek} />;
}

function ProposalSheetBody({ p, onClose, showWeek }: { p: Proposal; onClose: () => void; showWeek: (date: string) => void }) {
  const { state } = useApp();
  const { apply, dismiss } = useProposalActions(p);
  const scale = proposalScale(state, p);
  const first = firstDate(state, p);
  const open = p.status === "open";
  const live = liveEdits(state, p);
  return (
    <Sheet
      title={open ? "Review proposal" : "Proposal"}
      onClose={onClose}
      footer={
        open ? (
          <>
            <Button
              variant="ghost"
              onClick={() => {
                dismiss();
                onClose();
              }}
            >
              Dismiss
            </Button>
            {first && (
              <Button
                onClick={() => {
                  onClose();
                  showWeek(first);
                }}
              >
                See it in the week
              </Button>
            )}
            <Button
              variant="primary"
              className="ml-auto min-w-28"
              disabled={live.length === 0}
              onClick={() => {
                apply();
                onClose();
              }}
            >
              Apply
            </Button>
          </>
        ) : undefined
      }
    >
      <div className="space-y-4">
        <div>
          <p className="flex items-center gap-1.5 text-xs font-semibold text-plum">
            <Icon name={p.origin === "you" ? "edit" : "spark"} className="size-3.5" /> {ORIGIN_LABELS[p.origin]}
            <span className="ml-1">
              <WhyLink proposalId={p.id} label={p.origin === "requested" ? "Discuss" : "Why?"} before={onClose} />
            </span>
          </p>
          <h3 className="mt-1 font-display text-xl font-semibold">{p.title}</h3>
          <p className="mt-1 text-sm text-muted">{p.rationale}</p>
          {scale && <p className="mt-2 text-sm font-semibold text-plum">This {scale}.</p>}
        </div>
        {open ? (
          <Notice tone="plum">Nothing changes until you apply. After that you can undo it until any workout it touches gets an outcome.</Notice>
        ) : (
          <Notice>{p.status === "applied" ? "Applied. See the change history in Week." : "Dismissed. Nothing changed."}</Notice>
        )}
        <ol className="space-y-2">
          {p.edits.map((e, i) => {
            const live_ = isLive(state, e);
            return (
              <li key={i} className={`rounded-2xl border border-dashed border-plum-soft p-3 ${live_ ? "" : "opacity-60"}`}>
                <div className="flex items-start gap-2">
                  <Pill tone={OP_TONES[e.op]}>{OP_LABELS[e.op]}</Pill>
                  <p className="min-w-0 flex-1 text-sm font-medium">{editSummary(state, e)}</p>
                </div>
                <p className="mt-1 text-xs text-muted">{e.why}</p>
                {!live_ && <p className="mt-1 text-xs text-faint">Left out: it has been recorded, and recorded plans are never changed.</p>}
              </li>
            );
          })}
        </ol>
      </div>
    </Sheet>
  );
}

/** Preview rows in the week view for open proposals. */
export function GhostRow({ ghost }: { ghost: Ghost }) {
  const { open } = useApp();
  const label =
    ghost.kind === "add" ? "Proposed" : ghost.kind === "remove" ? "Proposed removal" : ghost.kind === "moveIn" ? "Proposed move" : ghost.kind === "moveOut" ? "Proposed move" : "Proposed change";
  const text =
    ghost.kind === "add" || ghost.kind === "moveIn"
      ? ghost.kind === "add"
        ? `+ ${ghost.plan.title}`
        : `${ghost.plan.title} moves here from ${shortDate(ghost.plan.date)}`
      : `${ghost.plan.title}: ${ghost.text}`;
  return (
    <li>
      <button
        type="button"
        onClick={() => open({ kind: "proposal", proposalId: ghost.proposal.id })}
        className="flex w-full items-start gap-2 rounded-2xl border border-dashed border-plum/40 bg-plum-soft/40 p-2 text-left hover:bg-plum-soft"
      >
        <Icon name={ghost.proposal.origin === "you" ? "edit" : "spark"} className="mt-0.5 size-4 shrink-0 text-plum" />
        <span className="min-w-0 flex-1">
          <span className={`block text-sm font-semibold text-plum ${ghost.kind === "remove" ? "line-through" : ""}`}>{text}</span>
          <span className="block truncate text-xs text-muted">{ghost.why}</span>
        </span>
        <span className="shrink-0 rounded-full bg-card px-2 py-0.5 text-[11px] font-semibold text-plum">{label}</span>
      </button>
    </li>
  );
}

// ---- Programs ----

function programPlans(plans: PlanItem[], programId: string) {
  return plans.filter((p) => p.programId === programId).sort((a, b) => a.date.localeCompare(b.date));
}

function programStatus(program: Program, plans: PlanItem[], today: string) {
  const mine = programPlans(plans, program.id);
  if (mine.length === 0) return null;
  const started = addDays(weekStart(mine[0].date), 0);
  const week = Math.min(program.weeks, Math.max(1, Math.floor((new Date(`${today}T12:00`).getTime() - new Date(`${started}T12:00`).getTime()) / (7 * 86_400_000)) + 1));
  return { started, week, recorded: mine.filter((p) => p.outcome).length, total: mine.length };
}

export function ProgramsSection({ heading = true }: { heading?: boolean }) {
  const { state, today, open } = useApp();
  return (
    <section className={heading ? "space-y-2 pt-4" : "space-y-2"}>
      {heading && <h2 className="font-display text-xl font-semibold">Programs</h2>}
      <ul className="space-y-2">
        {state.programs.map((program) => {
          const status = programStatus(program, state.plans, today);
          return (
            <li key={program.id}>
              <button type="button" className="w-full rounded-3xl bg-card p-4 text-left shadow-soft hover:bg-cream" onClick={() => open({ kind: "program", programId: program.id })}>
                <span className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold">{program.name}</span>
                  {program.origin === "agent" && (
                    <Pill tone="plum">
                      <Icon name="spark" className="size-3" /> From an agent suggestion
                    </Pill>
                  )}
                </span>
                <span className="mt-0.5 block text-sm text-muted">{program.description}</span>
                <span className="mt-1 block text-xs font-semibold text-pine-strong">
                  {status ? `Week ${status.week} of ${program.weeks} · started ${shortDate(status.started)} · ${status.recorded} of ${status.total} recorded` : `${program.weeks} weeks · not started`}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

export function ProgramSheet({ programId, onClose }: { programId: string; onClose: () => void }) {
  const { state, today, dispatch, open, toast, askAgent } = useApp();
  const program = state.programs.find((p) => p.id === programId);
  const nextMonday = addDays(weekStart(today), 7);
  const [start, setStart] = useState(nextMonday);
  if (!program) return null;
  const status = programStatus(program, state.plans, today);
  const mine = programPlans(state.plans, program.id);
  const weeks = Array.from({ length: program.weeks }, (_, i) => i + 1);
  const draft = (p: Proposal | null, none: string) => {
    if (!p || p.edits.length === 0) return toast({ message: none });
    dispatch({ type: "addProposal", proposal: p });
    open({ kind: "proposal", proposalId: p.id });
  };
  return (
    <Sheet title={program.name} onClose={onClose}>
      <div className="space-y-4">
        <p className="text-sm text-muted">{program.description}</p>
        {status ? (
          <>
            <Notice>
              Week {status.week} of {program.weeks}. Its workouts are ordinary planned workouts: move, skip, edit or replace any one of them. Changes across the program go
              through a proposal.
            </Notice>
            <div>
              <p className="mb-1.5 flex items-center gap-1.5 text-sm font-semibold text-plum">
                <Icon name="spark" className="size-4" /> Ask the agent <span className="font-normal text-muted">(simulated)</span>
              </p>
              <p className="mb-1.5 text-xs text-muted">Opens your conversation with the agent, where you can see what it looks at and preview what it drafts.</p>
              <div className="flex flex-wrap gap-1.5">
                {AGENT_REQUESTS.map((r) => (
                  <Button key={r.id} className="min-h-9 border border-plum-soft bg-card text-plum hover:bg-plum-soft" onClick={() => askAgent(r.label)}>
                    {r.label}
                  </Button>
                ))}
              </div>
            </div>
          </>
        ) : (
          <div className="space-y-2 rounded-2xl bg-cream p-3">
            <Field label="Start on" hint="Starting creates ordinary planned workouts. You'll see them previewed before anything is added.">
              <input type="date" className={inputClass} value={start} min={today} onChange={(e) => setStart(e.target.value)} />
            </Field>
            <Button variant="primary" className="w-full" onClick={() => draft(draftStartProgram(state, program.id, start), "Start a season before starting a program.")}>
              Preview the start
            </Button>
          </div>
        )}
        <ol className="space-y-2">
          {weeks.map((w) => {
            const slots = program.slots.filter((s) => s.week === w);
            const planned = mine.filter((p) => p.programWeek === w);
            return (
              <li key={w} className="rounded-2xl border border-line p-3">
                <p className="text-xs font-semibold tracking-wide text-muted uppercase">
                  Week {w}
                  {status?.week === w && <span className="ml-2 rounded-full bg-pine px-2 py-0.5 text-white normal-case">This week</span>}
                </p>
                <ul className="mt-1 space-y-1">
                  {(status ? planned : slots).map((x, i) => {
                    const plan = status ? (x as PlanItem) : undefined;
                    const title = plan ? plan.title : (state.templates.find((t) => t.id === (x as (typeof slots)[number]).templateId)?.name ?? "Workout");
                    const day = plan ? shortDate(plan.date) : ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][(x as (typeof slots)[number]).weekday];
                    return (
                      <li key={plan?.id ?? i} className="flex items-center justify-between gap-2 text-sm">
                        <span>
                          <span className="font-medium">{title}</span> <span className="text-muted">· {day}</span>
                        </span>
                        {plan && (plan.outcome ? <OutcomePill kind={plan.outcome.kind} /> : <UnrecordedPill future={plan.date > today} />)}
                      </li>
                    );
                  })}
                  {status && planned.length === 0 && <li className="text-sm text-faint">No workouts this week</li>}
                </ul>
              </li>
            );
          })}
        </ol>
      </div>
    </Sheet>
  );
}

// ---- Change history ----

function ChangeRow({ change }: { change: Change }) {
  const { state, today, dispatch, toast } = useApp();
  const [expanded, setExpanded] = useState(false);
  const blocker = undoBlocker(state, change);
  const shown = expanded ? change.edits : change.edits.slice(0, 2);
  return (
    <li className="py-3">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className={`text-sm font-semibold ${change.undoneOn ? "text-muted line-through" : ""}`}>{change.title}</p>
          <p className="text-xs text-muted">
            Applied {shortDate(change.appliedOn)} · {change.origin === "suggestion" ? "from an agent suggestion" : change.origin === "requested" ? "drafted by the agent at your request" : "drafted by Koach from your choice"}{" "}
            <WhyLink proposalId={change.proposalId} />
          </p>
        </div>
        {!blocker && (
          <Button
            className="min-h-9 shrink-0 px-3"
            onClick={() => {
              dispatch({ type: "undoChange", id: change.id, today });
              toast({ message: `Undone: ${change.title}` });
            }}
          >
            Undo
          </Button>
        )}
      </div>
      <ul className="mt-1 space-y-0.5 text-xs text-muted">
        {shown.map((e, i) => (
          <li key={i}>· {e.summary}</li>
        ))}
      </ul>
      {change.edits.length > 2 && (
        <button type="button" className="mt-0.5 text-xs font-semibold text-pine-strong" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
          {expanded ? "Show fewer" : `and ${change.edits.length - 2} more`}
        </button>
      )}
      {blocker && <p className="mt-1 text-xs text-faint">{blocker}</p>}
    </li>
  );
}

export function ChangeHistory({ heading = true }: { heading?: boolean }) {
  const { state } = useApp();
  const changes = [...state.changes].reverse();
  return (
    <Card className={heading ? "" : "p-0 shadow-none"}>
      {heading && <h2 className="font-display text-lg font-semibold">Change history</h2>}
      <p className="text-xs text-muted">Every applied proposal, newest first. Undo works until any workout it touched gets an outcome.</p>
      {changes.length === 0 ? (
        <p className="mt-2 text-sm text-muted">No changes yet.</p>
      ) : (
        <ul className="divide-y divide-line">
          {changes.map((c) => (
            <ChangeRow key={c.id} change={c} />
          ))}
        </ul>
      )}
    </Card>
  );
}

// ---- Edit one planned workout ----

export function PlannedWorkoutSheet({ planId, onClose }: { planId: string; onClose: () => void }) {
  const { state, today, dispatch, open, toast } = useApp();
  const plan = state.plans.find((p) => p.id === planId);
  const [title, setTitle] = useState(plan?.title ?? "");
  const [date, setDate] = useState(plan?.date ?? today);
  const [targets, setTargets] = useState<TargetDraft[]>(() => targetDrafts(plan?.work));
  const [duration, setDuration] = useState(plan?.work?.kind === "cardio" ? String(plan.work.durationMin ?? "") : "");
  const [distance, setDistance] = useState(plan?.work?.kind === "cardio" ? String(plan.work.distanceMi ?? "") : "");
  const [intent, setIntent] = useState(plan?.work?.kind === "cardio" ? (plan.work.intent ?? "") : "");
  const [error, setError] = useState<string | null>(null);
  if (!plan) return null;
  const program = state.programs.find((p) => p.id === plan.programId);

  const parsed = (): { title: string; work?: Work } | null => {
    if (!title.trim()) {
      setError("Name the workout.");
      return null;
    }
    if (plan.work?.kind === "strength") {
      const exercises = parseTargets(targets, state.exercises);
      if (typeof exercises === "string") {
        setError(exercises);
        return null;
      }
      return { title: title.trim(), work: { kind: "strength", exercises } };
    }
    const d = parseAmount(duration);
    const dist = parseAmount(distance);
    if (d === "invalid" || dist === "invalid") {
      setError("Duration and distance must be zero or more.");
      return null;
    }
    return { title: title.trim(), work: { kind: "cardio", durationMin: d, distanceMi: dist, intent: intent.trim() || undefined } };
  };

  return (
    <Sheet
      title="Edit planned workout"
      onClose={onClose}
      footer={
        plan.outcome ? undefined : (
          <>
            {program && (
              <Button
                onClick={() => {
                  const next = parsed();
                  if (!next) return;
                  const proposal = draftLaterWeeks(state, plan.id, next);
                  if (!proposal) return;
                  dispatch({ type: "addProposal", proposal });
                  onClose();
                  open({ kind: "proposal", proposalId: proposal.id });
                }}
              >
                This and later weeks…
              </Button>
            )}
            <Button
              variant="primary"
              className="ml-auto"
              onClick={() => {
                const next = parsed();
                if (!next) return;
                dispatch({ type: "updatePlan", id: plan.id, revision: { ...next, date } });
                toast({ message: `${next.title} on ${shortDate(date)} updated` });
                onClose();
              }}
            >
              Save this workout
            </Button>
          </>
        )
      }
    >
      <div className="space-y-4">
        <div className="flex items-center gap-3 rounded-2xl bg-cream p-3">
          <KindBadge icon={plan.activity ?? "other"} />
          <div className="min-w-0">
            <p className="font-semibold">{plan.title}</p>
            <p className="text-sm text-muted">
              {program ? `${program.name} · week ${plan.programWeek}` : "Planned workout"} · {plan.work ? summarizeWork(plan.work, state.exercises) : "No targets"}
            </p>
          </div>
        </div>
        {plan.outcome ? (
          <Notice>This workout has an outcome, so its plan stays as it was. A plan records what was intended.</Notice>
        ) : (
          <>
            {program && <Notice>Edit just this workout, or use “This and later weeks” to preview the same change across the rest of {program.name}.</Notice>}
            <div className="grid grid-cols-2 gap-3">
              <Field label="Name">
                <input className={inputClass} value={title} onChange={(e) => setTitle(e.target.value)} />
              </Field>
              <Field label="Date">
                <input type="date" className={inputClass} value={date} onChange={(e) => setDate(e.target.value)} />
              </Field>
            </div>
            {plan.work?.kind === "strength" ? (
              <TargetsEditor targets={targets} onChange={setTargets} />
            ) : (
              <>
                <div className="grid grid-cols-2 gap-3">
                  <Field label="Minutes">
                    <input className={inputClass} inputMode="decimal" value={duration} onChange={(e) => setDuration(e.target.value)} />
                  </Field>
                  <Field label="Miles">
                    <input className={inputClass} inputMode="decimal" value={distance} onChange={(e) => setDistance(e.target.value)} />
                  </Field>
                </div>
                <Field label="Intent (optional)">
                  <input className={inputClass} value={intent} onChange={(e) => setIntent(e.target.value)} />
                </Field>
              </>
            )}
          </>
        )}
        <ErrorText error={error} />
      </div>
    </Sheet>
  );
}

// ---- Suggestions, reviewed one at a time ----

export function SuggestionsSheet({ onClose }: { onClose: () => void }) {
  const { state } = useApp();
  const open = state.proposals.filter((p) => p.status === "open" && p.origin === "suggestion");
  const [index, setIndex] = useState(0);
  const i = Math.min(index, open.length - 1);
  const current = open[i];
  return (
    <Sheet title="Suggestions" onClose={onClose}>
      {!current ? (
        <div className="py-6 text-center">
          <p className="font-display text-lg font-semibold">All caught up</p>
          <p className="mt-1 text-sm text-muted">Nothing changed that you didn't apply.</p>
          <Button variant="primary" className="mt-4" onClick={onClose}>
            Done
          </Button>
        </div>
      ) : (
        <div className="space-y-3">
          <ul>
            <ProposalCard key={current.id} proposal={current} />
          </ul>
          {open.length > 1 && (
            <div className="flex items-center justify-between">
              <Button variant="ghost" className="min-h-9 px-3" disabled={i === 0} onClick={() => setIndex(i - 1)} aria-label="Previous suggestion">
                <Icon name="left" className="size-4" />
              </Button>
              <p className="text-xs text-muted tabular-nums">
                {i + 1} of {open.length}
              </p>
              <Button variant="ghost" className="min-h-9 px-3" disabled={i === open.length - 1} onClick={() => setIndex(i + 1)} aria-label="Next suggestion">
                <Icon name="right" className="size-4" />
              </Button>
            </div>
          )}
        </div>
      )}
    </Sheet>
  );
}

// ---- Workouts, programs and change history, opened from the week ----

const LIBRARY_TITLES = { workouts: "Your workouts", programs: "Programs", changes: "Change history" } as const;

export function LibrarySheet({ section, onClose }: { section: keyof typeof LIBRARY_TITLES; onClose: () => void }) {
  const { state, open } = useApp();
  return (
    <Sheet title={LIBRARY_TITLES[section]} onClose={onClose}>
      {section === "programs" && <ProgramsSection heading={false} />}
      {section === "changes" && <ChangeHistory heading={false} />}
      {section === "workouts" && (
        <div className="space-y-2">
          <div className="flex gap-1">
            <Button variant="ghost" className="-ml-3" onClick={() => open({ kind: "template" })}>
              <Icon name="plus" className="size-4" /> New workout
            </Button>
            <Button variant="ghost" onClick={() => open({ kind: "exercises" })}>
              Exercise library
            </Button>
          </div>
          <ul className="space-y-1">
            {state.templates.map((tpl) => (
              <li key={tpl.id}>
                <button type="button" className="flex w-full items-center gap-3 rounded-2xl p-2 text-left hover:bg-cream" onClick={() => open({ kind: "template", templateId: tpl.id })}>
                  <KindBadge icon={tpl.activity} small />
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm font-semibold">{tpl.name}</span>
                    <span className="block truncate text-xs text-muted">{summarizeWork(tpl.work, state.exercises)}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Sheet>
  );
}
