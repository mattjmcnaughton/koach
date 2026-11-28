// Programs, planned-workout editing, and the confirmation sheet for the person's own multi-item changes.
import { useState } from "react";
import { useApp } from "./context";
import { type PlanItem, type Program, type Work, addDays, inOpenPause, shortDate, summarizeWork, weekStart } from "./domain";
import { AGENT_REQUESTS, type PersonChange, applyWrites, countText, laterWeeksChange, startProgramChange } from "./offers";
import { ErrorText, Notice, type TargetDraft, TargetsEditor, parseAmount, parseTargets, targetDrafts } from "./sheets";
import { Button, FailureNote, Field, Icon, KindBadge, OutcomePill, Pill, Sheet, UnrecordedPill, inputClass } from "./ui";

// ---- Confirming the person's own change ----

/**
 * The person's own change that touches several things at once: it lists every
 * write, then applies whole on Confirm. Cancel changes nothing. It is not an
 * offer and never waits in the conversation.
 */
export function ConfirmSheet({ change, onClose }: { change: PersonChange; onClose: () => void }) {
  const { state, today, dispatch, toast } = useApp();
  const [kept, setKept] = useState(() => change.writes.map(() => true));
  const [failure, setFailure] = useState<{ line: string; why: string } | null>(null);
  const writes = change.writes.filter((_, i) => kept[i]);
  const confirm = () => {
    // Checked against the data as it is now; if any line is refused, nothing is applied.
    const result = applyWrites(state, writes, today);
    if (!result.ok) return setFailure(result);
    dispatch({ type: "applyChange", writes, today });
    toast({ message: change.done });
    onClose();
  };
  return (
    <Sheet
      title={change.title}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" className="ml-auto min-w-28" disabled={writes.length === 0} onClick={confirm}>
            Confirm
          </Button>
        </>
      }
    >
      <div className="space-y-3">
        <p className="text-sm text-muted">{change.note}</p>
        <ul className="divide-y divide-line overflow-hidden rounded-2xl bg-cream" aria-label="What will change">
          {change.writes.map((w, i) => (
            <li key={w.line}>
              {change.pick ? (
                <label className="flex min-h-11 cursor-pointer items-center gap-3 px-3 py-2 text-sm hover:bg-cream-deep/60">
                  <input type="checkbox" className="size-4.5 shrink-0 accent-pine" checked={kept[i]} onChange={(e) => setKept(kept.map((k, j) => (j === i ? e.target.checked : k)))} />
                  <span className={kept[i] ? "" : "text-faint"}>{w.line}</span>
                </label>
              ) : (
                <p className="flex min-h-11 items-center px-3 py-2 text-sm">{w.line}</p>
              )}
            </li>
          ))}
        </ul>
        <p className="px-1 text-xs font-semibold text-muted">{countText(state, writes) || "Nothing chosen"}</p>
        {failure && (
          <FailureNote>
            Nothing changed. “{failure.line}” was refused. {failure.why}
          </FailureNote>
        )}
      </div>
    </Sheet>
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
                      <Icon name="spark" className="size-3" /> Offered by an agent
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
  const { state, today, open, toast, askAgent } = useApp();
  const program = state.programs.find((p) => p.id === programId);
  const nextMonday = addDays(weekStart(today), 7);
  const [start, setStart] = useState(nextMonday);
  if (!program) return null;
  const status = programStatus(program, state.plans, today);
  const mine = programPlans(state.plans, program.id);
  const weeks = Array.from({ length: program.weeks }, (_, i) => i + 1);
  const startProgram = () => {
    const change = startProgramChange(state, program.id, start);
    if (!change || change.writes.length === 0) return toast({ message: state.currentSeasonId ? "Unpause to plan." : "Start a season before starting a program." });
    open({ kind: "confirm", change });
  };
  return (
    <Sheet title={program.name} onClose={onClose}>
      <div className="space-y-4">
        <p className="text-sm text-muted">{program.description}</p>
        {status ? (
          <>
            <p className="text-sm font-semibold text-pine-strong">
              Week {status.week} of {program.weeks}
            </p>
            <div>
              <p className="mb-1.5 flex items-center gap-1.5 text-sm font-semibold text-plum">
                <Icon name="spark" className="size-4" /> Ask Koach
              </p>
              <div className="flex flex-wrap gap-1.5">
                {AGENT_REQUESTS.map((r) => (
                  <Button key={r.id} className="min-h-11 border border-plum-soft bg-card text-plum hover:bg-plum-soft" onClick={() => askAgent(r.label)}>
                    {r.label}
                  </Button>
                ))}
              </div>
            </div>
          </>
        ) : (
          <div className="space-y-2 rounded-2xl bg-cream p-3">
            <Field label="Start on" hint="Starting adds ordinary planned workouts. You'll see the list before anything is added.">
              <input type="date" className={inputClass} value={start} min={today} onChange={(e) => setStart(e.target.value)} />
            </Field>
            <Button variant="primary" className="w-full" onClick={startProgram}>
              Start…
            </Button>
          </div>
        )}
        <ol className="space-y-2">
          {weeks.map((w) => {
            const slots = program.slots.filter((s) => s.week === w);
            const planned = mine.filter((p) => p.programWeek === w);
            return (
              <li key={w} className="rounded-2xl border border-line p-3">
                <p className="text-xs font-semibold text-muted">
                  Week {w}
                  {status?.week === w && <span className="ml-2 rounded-full bg-pine px-2 py-0.5 text-white">This week</span>}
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
                  const change = laterWeeksChange(state, plan.id, next);
                  if (!change) return;
                  // The confirmation takes this sheet's place: Confirm applies the change, Cancel leaves every workout as it was.
                  onClose();
                  open({ kind: "confirm", change });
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
                if (date !== plan.date && inOpenPause(state, date)) return setError("Unpause to plan.");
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
            {program && <Notice>Save just this workout, or use “This and later weeks” to make the same change across the rest of {program.name}.</Notice>}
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

// ---- Workouts and programs, opened from the week ----

const LIBRARY_TITLES = { workouts: "Your workouts", programs: "Programs" } as const;

export function LibrarySheet({ section, onClose }: { section: keyof typeof LIBRARY_TITLES; onClose: () => void }) {
  const { state, open } = useApp();
  return (
    <Sheet title={LIBRARY_TITLES[section]} onClose={onClose}>
      {section === "programs" && <ProgramsSection heading={false} />}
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
