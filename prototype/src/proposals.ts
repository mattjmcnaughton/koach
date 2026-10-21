// Proposals, suggestions, applied changes and undo. A proposal edits only
// unrecorded plan items; once any plan item a change touched gets an outcome,
// the change is permanent history.
import {
  type AppliedEdit,
  type Change,
  type PlanItem,
  type PlanRevision,
  type Proposal,
  type ProposalEdit,
  type SetTarget,
  type State,
  type Work,
  OUTCOME_LABELS,
  addDays,
  daysBetween,
  entryTitle,
  exerciseName,
  fromISO,
  openPause,
  shortDate,
  summarizeWork,
  uid,
  weekStart,
} from "./domain";
import { allPractices, formatAmount, unitFor } from "./practices";

export function setTarget(state: State, practiceId: string, value: number | undefined, from: string): State {
  return {
    ...state,
    seasons: state.seasons.map((s) => ({
      ...s,
      goals: s.goals.map((g) => ({
        ...g,
        practices: g.practices.map((p) =>
          // A new target applies from today; earlier periods keep the one that applied then.
          // Its direction and tolerance carry over from the target it replaces.
          p.id === practiceId ? { ...p, targets: [...p.targets.filter((t) => t.from < from), { ...p.targets[p.targets.length - 1], from, value }] } : p,
        ),
      })),
    })),
  };
}

// ---- Reading proposals ----

const weekLabel = (p: PlanItem) => (p.programWeek ? ` (week ${p.programWeek})` : "");

/** Plan edits whose plan item is gone or now has an outcome drop out: recorded plans are never touched. */
export function isLive(state: State, e: ProposalEdit): boolean {
  if (e.op === "pause") return openPause(state) === undefined;
  if (e.op === "unpause") return openPause(state) !== undefined;
  if (e.op === "setOutcome" && !state.entries.some((x) => x.id === e.entryId)) return false;
  if (e.op !== "revise" && e.op !== "remove" && e.op !== "setOutcome") return true;
  const plan = state.plans.find((p) => p.id === e.planId);
  return plan !== undefined && plan.outcome === undefined;
}

export function liveEdits(state: State, p: Proposal): ProposalEdit[] {
  return p.edits.filter((e) => isLive(state, e));
}

/** Only what differs, e.g. "move to Wed, Oct 21" or "Bench press 3×6–8". */
function revisionText(state: State, after: PlanRevision, plan: PlanItem): string {
  const parts: string[] = [];
  if (after.date && after.date !== plan.date) parts.push(`move to ${shortDate(after.date)}`);
  if (after.title && after.title !== plan.title) parts.push(`rename to ${after.title}`);
  if (after.work && JSON.stringify(after.work) !== JSON.stringify(plan.work)) {
    const before = plan.work;
    if (after.work.kind === "strength" && before?.kind === "strength") {
      const same = (x: unknown) => before.exercises.some((y) => JSON.stringify(y) === JSON.stringify(x));
      const changed = after.work.exercises.filter((x) => !same(x));
      const afterIds = after.work.exercises.map((x) => x.exerciseId);
      const dropped = before.exercises.filter((y) => !afterIds.includes(y.exerciseId));
      if (changed.length) parts.push(summarizeWork({ kind: "strength", exercises: changed }, state.exercises));
      if (dropped.length) parts.push(`no ${dropped.map((d) => exerciseName(state.exercises, d.exerciseId)).join(", ")}`);
    } else {
      parts.push(`targets: ${summarizeWork(after.work, state.exercises)}`);
    }
  }
  return parts.join(" · ") || "no difference";
}

export function editSummary(state: State, e: ProposalEdit): string {
  switch (e.op) {
    case "add":
      return `Add ${e.plan.title} on ${shortDate(e.plan.date)}${weekLabel(e.plan)}`;
    case "revise": {
      const plan = state.plans.find((p) => p.id === e.planId);
      return plan ? `${plan.title} on ${shortDate(plan.date)}${weekLabel(plan)}: ${revisionText(state, e.after, plan)}` : "A plan item that no longer exists";
    }
    case "remove": {
      const plan = state.plans.find((p) => p.id === e.planId);
      return plan ? `Remove ${plan.title} on ${shortDate(plan.date)}${weekLabel(plan)}` : "A plan item that no longer exists";
    }
    case "setTarget": {
      const found = allPractices(state, state.currentSeasonId).find((x) => x.practice.id === e.practiceId)?.practice;
      const unit = found && found.measure.kind !== "checkin" ? unitFor(found.measure.matcher) : "";
      return `${found?.title ?? "Practice"}: new target ${formatAmount(e.value, unit)}, from today`;
    }
    case "addEntry":
      return `Add “${entryTitle(e.entry)}” to the log`;
    case "setOffDay":
      return `Make ${shortDate(e.date)} an off day`;
    case "pause":
      return `Pause from ${shortDate(e.start)}: every day is an off day until you unpause`;
    case "unpause":
      return `End the pause: back from ${shortDate(e.date)}`;
    case "setOutcome": {
      const plan = state.plans.find((p) => p.id === e.planId);
      const entry = state.entries.find((x) => x.id === e.entryId);
      const label = plan?.kind === "rest" ? "Planned rest" : (plan?.title ?? "A plan item");
      return `${label} on ${plan ? shortDate(plan.date) : "its date"}: ${OUTCOME_LABELS[e.kind].toLowerCase()}${entry ? ` by ${entryTitle(entry)}` : ""}`;
    }
  }
}

function planOf(state: State, e: ProposalEdit): PlanItem | undefined {
  if (e.op === "add") return e.plan;
  if (e.op === "revise" || e.op === "remove" || e.op === "setOutcome") return state.plans.find((p) => p.id === e.planId);
  return undefined;
}

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** What a proposal touches, e.g. "6 workouts", "1 practice target" or "14 plan items · 1 pause". */
export function proposalCount(state: State, p: Proposal): string {
  const live = liveEdits(state, p);
  const parts: string[] = [];
  const plans = live.filter((e) => e.op === "add" || e.op === "revise" || e.op === "remove" || e.op === "setOutcome").map((e) => planOf(state, e));
  if (plans.length) parts.push(plural(plans.length, plans.every((x) => x?.kind === "workout") ? "workout" : "plan item"));
  const targets = live.filter((e) => e.op === "setTarget").length;
  if (targets) parts.push(plural(targets, "practice target"));
  const entries = live.filter((e) => e.op === "addEntry").length;
  if (entries) parts.push(plural(entries, "entry", "entries"));
  const offDays = live.filter((e) => e.op === "setOffDay").length;
  if (offDays) parts.push(plural(offDays, "off day"));
  if (live.some((e) => e.op === "pause" || e.op === "unpause")) parts.push("1 pause");
  return parts.join(" · ") || "Nothing left to change";
}

/** The scale of a proposal's plan edits, e.g. "changes 6 workouts in weeks 4–9". */
export function proposalScale(state: State, p: Proposal): string | null {
  const edits = liveEdits(state, p).filter((e) => e.op === "add" || e.op === "revise" || e.op === "remove");
  if (edits.length === 0) return null;
  const plans = edits.map((e) => planOf(state, e)).filter((x): x is PlanItem => x !== undefined);
  const verb = edits.every((e) => e.op === "add") ? "adds" : edits.every((e) => e.op === "remove") ? "removes" : "changes";
  const noun = plans.every((x) => x.kind === "workout") ? "workout" : "plan item";
  const count = `${verb} ${edits.length} ${noun}${edits.length === 1 ? "" : "s"}`;
  const weeks = plans.map((x) => x.programWeek).filter((w): w is number => w !== undefined);
  if (weeks.length === plans.length && weeks.length > 0) {
    const lo = Math.min(...weeks);
    const hi = Math.max(...weeks);
    return `${count} in ${lo === hi ? `week ${lo}` : `weeks ${lo}–${hi}`}`;
  }
  const dates = plans.map((x) => x.date).sort();
  return `${count}, ${dates[0] === dates[dates.length - 1] ? shortDate(dates[0]) : `${shortDate(dates[0])} – ${shortDate(dates[dates.length - 1])}`}`;
}

/** First date a proposal touches, for jumping to it in the week view. */
export function firstDate(state: State, p: Proposal): string | undefined {
  return liveEdits(state, p)
    .map((e) => (e.op === "setOffDay" || e.op === "unpause" ? e.date : e.op === "pause" ? e.start : planOf(state, e)?.date))
    .filter((d): d is string => d !== undefined)
    .sort()[0];
}

export type Ghost =
  | { kind: "add"; proposal: Proposal; plan: PlanItem; why: string }
  | { kind: "revise" | "remove" | "moveOut"; proposal: Proposal; plan: PlanItem; text: string; why: string }
  | { kind: "moveIn"; proposal: Proposal; plan: PlanItem; why: string };

/** Preview rows for open proposals on a date. Nothing changes until Apply. */
export function ghostsOn(state: State, date: string): Ghost[] {
  const out: Ghost[] = [];
  for (const proposal of state.proposals) {
    if (proposal.status !== "open") continue;
    for (const e of liveEdits(state, proposal)) {
      if (e.op === "add" && e.plan.date === date) out.push({ kind: "add", proposal, plan: e.plan, why: e.why });
      const plan = planOf(state, e);
      if (!plan) continue;
      if (e.op === "remove" && plan.date === date) out.push({ kind: "remove", proposal, plan, text: "Remove", why: e.why });
      if (e.op === "revise") {
        const moving = e.after.date !== undefined && e.after.date !== plan.date;
        if (moving && e.after.date === date) out.push({ kind: "moveIn", proposal, plan, why: e.why });
        if (plan.date === date) out.push({ kind: moving ? "moveOut" : "revise", proposal, plan, text: revisionText(state, e.after, plan), why: e.why });
      }
    }
  }
  return out;
}

// ---- Applying and undoing ----

export function applyProposal(state: State, id: string, today: string, value?: number): State {
  const proposal = state.proposals.find((p) => p.id === id);
  if (!proposal || proposal.status !== "open") return state;
  let next: State = state;
  const applied: AppliedEdit[] = [];
  for (const e of liveEdits(state, proposal)) {
    const summary = editSummary(next, e.op === "setTarget" && value !== undefined ? { ...e, value } : e);
    switch (e.op) {
      case "add": {
        const plan = { ...structuredClone(e.plan), seasonId: next.currentSeasonId ?? e.plan.seasonId };
        next = { ...next, plans: [...next.plans, plan] };
        applied.push({ op: "add", planId: plan.id, summary });
        break;
      }
      case "revise": {
        const plan = next.plans.find((p) => p.id === e.planId) as PlanItem;
        const before: PlanRevision = {};
        for (const key of Object.keys(e.after) as (keyof PlanRevision)[]) Object.assign(before, { [key]: structuredClone(plan[key]) });
        next = { ...next, plans: next.plans.map((p) => (p.id === e.planId ? { ...p, ...structuredClone(e.after) } : p)) };
        applied.push({ op: "revise", planId: e.planId, before, summary });
        break;
      }
      case "remove": {
        const plan = next.plans.find((p) => p.id === e.planId) as PlanItem;
        next = { ...next, plans: next.plans.filter((p) => p.id !== e.planId) };
        applied.push({ op: "remove", plan, summary });
        break;
      }
      case "setTarget": {
        const practice = allPractices(next, next.currentSeasonId).find((x) => x.practice.id === e.practiceId)?.practice;
        if (!practice) break;
        applied.push({ op: "setTarget", practiceId: e.practiceId, before: practice.targets, summary });
        next = setTarget(next, e.practiceId, value ?? e.value, today);
        break;
      }
      case "addEntry": {
        const entryId = uid("e");
        next = { ...next, entries: [...next.entries, { ...e.entry, id: entryId }] };
        applied.push({ op: "addEntry", entryId, summary });
        break;
      }
      case "setOffDay": {
        applied.push({ op: "setOffDay", date: e.date, summary });
        next = { ...next, offDays: [...next.offDays.filter((d) => d !== e.date), e.date] };
        break;
      }
      case "pause": {
        applied.push({ op: "pause", start: e.start, summary });
        next = { ...next, pauses: [...next.pauses, { start: e.start }] };
        break;
      }
      case "unpause": {
        const pause = openPause(next);
        if (!pause) break;
        const end = addDays(e.date, -1);
        applied.push({ op: "unpause", before: pause, summary });
        // Ended before it began: nothing was ever paused.
        next = { ...next, pauses: end < pause.start ? next.pauses.filter((x) => x !== pause) : next.pauses.map((x) => (x === pause ? { ...x, end } : x)) };
        break;
      }
      case "setOutcome": {
        applied.push({ op: "setOutcome", planId: e.planId, summary });
        next = { ...next, plans: next.plans.map((p) => (p.id === e.planId ? { ...p, outcome: { kind: e.kind, entryId: e.entryId } } : p)) };
        break;
      }
    }
  }
  const change: Change = { id: uid("c"), proposalId: id, title: proposal.title, origin: proposal.origin, appliedOn: today, edits: applied, agent: proposal.agent };
  return {
    ...next,
    changes: [...next.changes, change],
    proposals: next.proposals.map((p) => (p.id === id ? { ...p, status: "applied" as const } : p)),
  };
}

/** Why a change can no longer be undone, or null while it still can. */
export function undoBlocker(state: State, change: Change): string | null {
  if (change.undoneOn) return `Undone ${shortDate(change.undoneOn)}`;
  for (const e of change.edits) {
    if (e.op === "add" || e.op === "revise") {
      const plan = state.plans.find((p) => p.id === e.planId);
      if (plan?.outcome) return `Permanent: ${plan.title} on ${shortDate(plan.date)} has an outcome`;
    }
    if (e.op === "addEntry" && state.plans.some((p) => p.outcome?.entryId === e.entryId)) return "Permanent: the entry it added fulfils a plan";
    if (e.op === "pause" && state.pauses.some((p) => p.start === e.start && p.end !== undefined)) return "The pause has ended; undo ending it first";
    if (e.op === "unpause" && openPause(state)) return "A pause is open";
  }
  return null;
}

/** Undo by change ID, or by the ID of the proposal that was applied. */
export function undoChange(state: State, id: string, today: string): State {
  const change = state.changes.find((c) => c.id === id || (c.proposalId === id && !c.undoneOn));
  if (!change || undoBlocker(state, change)) return state;
  let next = state;
  for (const e of [...change.edits].reverse()) {
    switch (e.op) {
      case "add":
        next = { ...next, plans: next.plans.filter((p) => p.id !== e.planId) };
        break;
      case "revise":
        next = { ...next, plans: next.plans.map((p) => (p.id === e.planId ? { ...p, ...structuredClone(e.before) } : p)) };
        break;
      case "remove":
        next = { ...next, plans: [...next.plans, e.plan] };
        break;
      case "setTarget":
        next = {
          ...next,
          seasons: next.seasons.map((s) => ({
            ...s,
            goals: s.goals.map((g) => ({ ...g, practices: g.practices.map((p) => (p.id === e.practiceId ? { ...p, targets: e.before } : p)) })),
          })),
        };
        break;
      case "addEntry":
        next = { ...next, entries: next.entries.filter((x) => x.id !== e.entryId) };
        break;
      case "setOffDay":
        next = { ...next, offDays: next.offDays.filter((d) => d !== e.date) };
        break;
      case "pause":
        next = { ...next, pauses: next.pauses.filter((p) => !(p.start === e.start && p.end === undefined)) };
        break;
      case "unpause":
        next = { ...next, pauses: [...next.pauses.filter((p) => p.start !== e.before.start), e.before] };
        break;
      case "setOutcome":
        next = { ...next, plans: next.plans.map((p) => (p.id === e.planId ? { ...p, outcome: undefined } : p)) };
        break;
    }
  }
  return { ...next, changes: next.changes.map((c) => (c.id === change.id ? { ...c, undoneOn: today } : c)) };
}

// ---- Drafting proposals ----

/** Koach drafts this when the person changes a program workout for "this and later weeks". */
export function draftLaterWeeks(state: State, planId: string, after: { title: string; work?: Work }): Proposal | null {
  const plan = state.plans.find((p) => p.id === planId);
  if (!plan?.programId) return null;
  const targets = state.plans
    .filter((p) => p.programId === plan.programId && p.title === plan.title && p.date >= plan.date && !p.outcome)
    .sort((a, b) => a.date.localeCompare(b.date));
  return {
    id: uid("prop"),
    title: `Change ${plan.title} from week ${plan.programWeek} on`,
    rationale: `Your edit to ${plan.title}, applied to it and every later unrecorded ${plan.title} in the program. Recorded workouts stay as they are.`,
    origin: "you",
    status: "open",
    edits: targets.map((p) => ({ op: "revise" as const, planId: p.id, after: { title: after.title, work: after.work }, why: `Week ${p.programWeek}: same targets as your edit.` })),
  };
}

/** Koach drafts this when the person makes a date with plan items an off day: the plans go, the day is set aside. */
export function draftOffDay(state: State, date: string): Proposal | null {
  const plans = state.plans.filter((p) => p.date === date && !p.outcome);
  if (plans.length === 0) return null;
  return {
    id: uid("prop"),
    title: `Make ${shortDate(date)} an off day`,
    rationale: "Nothing is planned on an off day, so its unrecorded plans are removed. Day practices aren't judged that day.",
    origin: "you",
    status: "open",
    edits: [...plans.map((p) => ({ op: "remove" as const, planId: p.id, why: "Off day: nothing planned." })), { op: "setOffDay" as const, date, why: "Set aside from the season." }],
  };
}

/** Koach drafts this when the person pauses the season: unrecorded plan items from the start date on go; recorded ones stay. */
export function draftPause(state: State, start: string): Proposal {
  const plans = state.plans.filter((p) => p.date >= start && !p.outcome).sort((a, b) => a.date.localeCompare(b.date));
  return {
    id: uid("prop"),
    title: `Pause the season from ${shortDate(start)}`,
    rationale: "Every day from then on is an off day until you unpause.",
    origin: "you",
    status: "open",
    edits: [{ op: "pause", start, why: "Day practices aren't judged, and weeks entirely inside the pause aren't either." }, ...plans.map((p) => ({ op: "remove" as const, planId: p.id, why: "Paused: nothing planned." }))],
  };
}

/**
 * Koach drafts this when the person ends the pause. Each program picks up from
 * its first removed workout, on that workout's weekday in the following week,
 * keeping its week numbers; other plan items dated from the first day back are
 * offered back unchanged. Ones dated inside the pause are not.
 */
export function draftResume(state: State, back: string): Proposal | null {
  const pause = openPause(state);
  if (!pause) return null;
  const change = [...state.changes].reverse().find((c) => !c.undoneOn && c.edits.some((e) => e.op === "pause" && e.start === pause.start));
  const removed = (change?.edits ?? []).flatMap((e) => (e.op === "remove" ? [e.plan] : []));
  // Ended before it began: everything comes back as it was.
  const early = back <= pause.start;
  const copy = (p: PlanItem, date: string): PlanItem => ({ ...structuredClone(p), id: uid("p"), date, outcome: undefined });
  const edits: ProposalEdit[] = [{ op: "unpause", date: back, why: "Days from then on count again." }];
  const programIds = [...new Set(removed.flatMap((p) => (p.programId ? [p.programId] : [])))];
  for (const programId of programIds) {
    const mine = removed.filter((p) => p.programId === programId).sort((a, b) => a.date.localeCompare(b.date));
    const first = mine[0];
    const weekday = (fromISO(first.date).getDay() + 6) % 7;
    const shift = early ? 0 : Math.max(0, daysBetween(first.date, addDays(weekStart(back), 7 + weekday)));
    const name = state.programs.find((x) => x.id === programId)?.name ?? "The program";
    for (const p of mine) edits.push({ op: "add", plan: copy(p, addDays(p.date, shift)), why: `${name} picks up where it stopped, at week ${first.programWeek}.` });
  }
  for (const p of removed.filter((x) => !x.programId && (early || x.date >= back)).sort((a, b) => a.date.localeCompare(b.date))) {
    edits.push({ op: "add", plan: copy(p, p.date), why: "Back as planned." });
  }
  return {
    id: uid("prop"),
    title: `Unpause from ${shortDate(back)}`,
    rationale: "Programs pick up from their first workout not done, the following week.",
    origin: "you",
    status: "open",
    edits,
  };
}

/** Starting a program creates ordinary planned workouts, previewed first. */
export function draftStartProgram(state: State, programId: string, start: string): Proposal | null {
  const program = state.programs.find((p) => p.id === programId);
  if (!program || !state.currentSeasonId) return null;
  const seasonId = state.currentSeasonId;
  const edits: ProposalEdit[] = [];
  for (const slot of program.slots) {
    const tpl = state.templates.find((t) => t.id === slot.templateId);
    if (!tpl) continue;
    const plan: PlanItem = {
      id: uid("p"),
      date: addDays(start, (slot.week - 1) * 7 + slot.weekday),
      seasonId,
      kind: "workout",
      title: tpl.name,
      activity: tpl.activity,
      work: structuredClone(tpl.work),
      programId: program.id,
      programWeek: slot.week,
    };
    edits.push({ op: "add", plan, why: `Week ${slot.week}: ${tpl.name}, copied from the template.` });
  }
  return { id: uid("prop"), title: `Start ${program.name} on ${shortDate(start)}`, rationale: program.description, origin: "you", status: "open", edits };
}

export const AGENT_REQUESTS = [
  { id: "travel", label: "I'm travelling next week" },
  { id: "rdl", label: "Swap deadlifts for Romanian deadlifts" },
] as const;

export type AgentRequest = (typeof AGENT_REQUESTS)[number]["id"];

/** The simulated agent drafting a program-wide proposal at the person's request. */
export function draftRequest(state: State, programId: string, request: AgentRequest, today: string): Proposal | null {
  const upcoming = state.plans.filter((p) => p.programId === programId && p.date > today && !p.outcome).sort((a, b) => a.date.localeCompare(b.date));
  if (request === "travel") {
    const nextMon = addDays(today, 7 - ((new Date(`${today}T12:00`).getDay() + 6) % 7));
    const away = upcoming.filter((p) => p.date >= nextMon && p.date < addDays(nextMon, 7));
    if (away.length === 0) return null;
    return {
      id: uid("prop"),
      title: "Clear next week for travel",
      rationale: "You're away next week, so I'd drop those sessions rather than squeeze them in. The rest of the program stays as it is.",
      origin: "requested",
      status: "open",
      edits: away.map((p) => ({ op: "remove" as const, planId: p.id, why: `Week ${p.programWeek}: you're travelling.` })),
    };
  }
  const rdl: SetTarget[] = Array.from({ length: 3 }, () => ({ type: "working" as const, reps: { kind: "exact" as const, reps: 8 }, load: { kind: "absolute" as const, value: 135 }, restSec: 120 }));
  const affected = upcoming.filter((p) => p.work?.kind === "strength" && p.work.exercises.some((x) => x.exerciseId === "ex-deadlift"));
  if (affected.length === 0) return null;
  return {
    id: uid("prop"),
    title: "Swap deadlifts for Romanian deadlifts",
    rationale: "Romanian deadlifts train the same hinge with less load on the lower back. I've started at 3 × 8 at 135 lb.",
    origin: "requested",
    status: "open",
    edits: affected.map((p) => ({
      op: "revise" as const,
      planId: p.id,
      after: {
        work:
          p.work?.kind === "strength"
            ? { ...p.work, exercises: p.work.exercises.map((x) => (x.exerciseId === "ex-deadlift" ? { exerciseId: "ex-rdl", sets: structuredClone(rdl) } : x)) }
            : p.work,
      },
      why: `Week ${p.programWeek}: Romanian deadlift 3 × 8 at 135 lb instead of deadlifts.`,
    })),
  };
}
