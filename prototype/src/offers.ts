// Offers and the person's own multi-item changes. Both are lists of writes that
// apply whole or not at all, checked against the data at that moment. An offer
// is an agent's, waits in the conversation and applies at most once; the
// person's own change is confirmed in a sheet and never waits.
import {
  type ExerciseTarget,
  type Offer,
  type PlanItem,
  type PlanRevision,
  type SetTarget,
  type State,
  type Work,
  type Write,
  addDays,
  appliesOn,
  daysBetween,
  exerciseName,
  fromISO,
  inOpenPause,
  isOffDay,
  openPause,
  shortDate,
  summarizeWork,
  uid,
  weekStart,
} from "./domain";
import { locateHabit } from "./habits";
import { describeSets } from "./training";

export function setTarget(state: State, habitId: string, value: number | undefined, from: string): State {
  return {
    ...state,
    seasons: state.seasons.map((s) => ({
      ...s,
      goals: s.goals.map((g) => ({
        ...g,
        systems: g.systems.map((sys) => ({
          ...sys,
          habits: sys.habits.map((p) =>
            // A new target applies from today; earlier periods keep the one that applied then.
            // Its direction and tolerance carry over from the target it replaces.
            p.id === habitId ? { ...p, targets: [...p.targets.filter((t) => t.from < from), { ...p.targets[p.targets.length - 1], from, value }] } : p,
          ),
        })),
      })),
    })),
  };
}

// ---- Applying writes ----

/** Why a write is refused against the data as it is now, or null when it can go ahead. */
function refusal(state: State, w: Write, today: string): string | null {
  const recorded = "It has an outcome now, and recorded plans are never changed.";
  switch (w.op) {
    case "add":
      if (inOpenPause(state, w.plan.date)) return "The season is paused then.";
      return isOffDay(state, w.plan.date) ? "That day is an off day now." : null;
    case "revise":
    case "remove": {
      const plan = state.plans.find((p) => p.id === w.planId);
      if (!plan) return "It is no longer planned.";
      if (plan.outcome) return recorded;
      if (w.op === "revise" && w.after.date !== undefined && w.after.date !== plan.date) {
        if (inOpenPause(state, w.after.date)) return "The season is paused then.";
        if (isOffDay(state, w.after.date)) return "The day it moves to is an off day now.";
      }
      return null;
    }
    case "setTarget": {
      const found = locateHabit(state, w.habitId);
      return found && [found.habit, found.system, found.goal].every((x) => appliesOn(x, today)) ? null : "That habit has ended.";
    }
    case "saveEntry": {
      if (w.planId === undefined) return null;
      const plan = state.plans.find((p) => p.id === w.planId);
      if (!plan) return "The plan it fulfils is no longer there.";
      return plan.outcome ? "The plan it fulfils has an outcome now." : null;
    }
    case "goalValue":
      return state.seasons.some((s) => s.goals.some((g) => g.id === w.goalId && appliesOn(g, today))) ? null : "That goal has ended.";
    case "setOffDay":
      if (openPause(state) && inOpenPause(state, w.date)) return "The season is paused then.";
      return state.plans.some((p) => p.date === w.date && !p.outcome) ? "Something is planned that day now." : null;
    case "pause":
      return openPause(state) ? "A pause is already open." : null;
    case "setUp":
      return null;
  }
}

function applyOne(state: State, w: Write, today: string): State {
  switch (w.op) {
    case "add":
      return { ...state, plans: [...state.plans, { ...structuredClone(w.plan), seasonId: state.currentSeasonId ?? w.plan.seasonId }] };
    case "revise":
      return { ...state, plans: state.plans.map((p) => (p.id === w.planId ? { ...p, ...structuredClone(w.after) } : p)) };
    case "remove": {
      const plan = state.plans.find((p) => p.id === w.planId) as PlanItem;
      // A pause remembers the plan items starting it removed, so ending it can offer them back.
      const pause = openPause(state);
      const pauses = pause && plan.date >= pause.start ? state.pauses.map((x) => (x === pause ? { ...x, removed: [...x.removed, plan] } : x)) : state.pauses;
      return { ...state, pauses, plans: state.plans.filter((p) => p.id !== w.planId) };
    }
    case "setTarget":
      return setTarget(state, w.habitId, w.value, today);
    case "saveEntry": {
      const entry = { ...w.entry, id: w.entryId } as State["entries"][number];
      const entries = state.entries.some((e) => e.id === w.entryId) ? state.entries.map((e) => (e.id === w.entryId ? entry : e)) : [...state.entries, entry];
      return { ...state, entries, plans: state.plans.map((p) => (p.id === w.planId ? { ...p, outcome: { kind: "done" as const, entryId: w.entryId } } : p)) };
    }
    case "goalValue":
      return {
        ...state,
        seasons: state.seasons.map((s) => ({
          ...s,
          goals: s.goals.map((g) => (g.id === w.goalId ? { ...g, values: [...g.values.filter((v) => v.on !== w.value.on), w.value].sort((a, b) => a.on.localeCompare(b.on)) } : g)),
        })),
      };
    case "setOffDay":
      return { ...state, offDays: [...state.offDays.filter((d) => d !== w.date), w.date] };
    case "pause":
      return { ...state, pauses: [...state.pauses, { start: w.start, removed: [] }] };
    case "setUp":
      return state;
  }
}

export type Applied = { ok: true; state: State } | { ok: false; line: string; why: string };

/** Runs every write in order, each checked against the data as the ones before it left it. If any is refused, nothing is applied. */
export function applyWrites(state: State, writes: Write[], today: string): Applied {
  let next = state;
  for (const w of writes) {
    const why = refusal(next, w, today);
    if (why) return { ok: false, line: w.line, why };
    next = applyOne(next, w, today);
  }
  return { ok: true, state: next };
}

/** The person's yes on an offer. Applied whole and dated, or refused whole with the line that failed. */
export function applyOffer(state: State, id: string, today: string): State {
  const offer = state.offers.find((o) => o.id === id);
  if (!offer || offer.status !== "open") return state;
  const result = applyWrites(state, offer.writes, today);
  const settle = (base: State, change: Partial<Offer>): State => ({ ...base, offers: base.offers.map((o) => (o.id === id ? { ...o, ...change } : o)) });
  return result.ok ? settle(result.state, { status: "applied", appliedOn: today }) : settle(state, { status: "failed", failure: { line: result.line, why: result.why } });
}

/** The newest open offer by its place in the conversation, and the turn it sits at. Today's one line opens the conversation there. */
export function latestOpenOffer(state: State): { offer: Offer; turnId: string } | undefined {
  for (const turn of [...state.conversation].reverse())
    for (const call of [...(turn.tools ?? [])].reverse()) {
      if (call.tool !== "offer_changes") continue;
      const offer = state.offers.find((o) => o.id === call.offerId);
      if (offer?.status === "open") return { offer, turnId: turn.id };
    }
  return undefined;
}

// ---- Describing writes ----

const weekLabel = (p: PlanItem) => (p.programWeek ? `, week ${p.programWeek}` : "");
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** JSON with keys in order, so two targets that say the same thing compare equal however they were built. */
function canonical(value: unknown): string {
  return JSON.stringify(value, (_, v) => (v && typeof v === "object" && !Array.isArray(v) ? Object.fromEntries(Object.entries(v).sort(([a], [b]) => a.localeCompare(b))) : v));
}

/** An exercise's working sets in a line, such as "Back squat 3 × 5 @ 145 lb". */
function targetLine(state: State, target: ExerciseTarget): string {
  const ex = state.exercises.find((x) => x.id === target.exerciseId);
  const working = target.sets.filter((x) => x.type === "working");
  const sets = describeSets({ ...target, sets: working.length ? working : target.sets }, ex, undefined).map((line) => line.split(" · ")[0]);
  return `${ex?.name ?? "Exercise"} ${sets.join(", ")}`;
}

/** Only what differs, such as "move to Wed, Oct 21" or "Back squat 3 × 5 @ 145 lb". */
function revisionText(state: State, after: PlanRevision, plan: PlanItem): string {
  const parts: string[] = [];
  if (after.date && after.date !== plan.date) parts.push(`move to ${shortDate(after.date)}`);
  if (after.title && after.title !== plan.title) parts.push(`rename to ${after.title}`);
  if (after.work && canonical(after.work) !== canonical(plan.work)) {
    const before = plan.work;
    if (after.work.kind === "strength" && before?.kind === "strength") {
      const same = (x: ExerciseTarget) => before.exercises.some((y) => canonical(y) === canonical(x));
      const changed = after.work.exercises.filter((x) => !same(x));
      const afterIds = after.work.exercises.map((x) => x.exerciseId);
      const dropped = before.exercises.filter((y) => !afterIds.includes(y.exerciseId));
      parts.push(...changed.map((x) => targetLine(state, x)));
      if (dropped.length) parts.push(`no ${dropped.map((d) => exerciseName(state.exercises, d.exerciseId)).join(", ")}`);
    } else {
      parts.push(summarizeWork(after.work, state.exercises));
    }
  }
  return parts.join(" · ") || "no difference";
}

const on = (p: PlanItem) => `${p.title} on ${shortDate(p.date)}${weekLabel(p)}`;

/** What a list of writes touches, such as "6 workouts · 1 habit target" or "2 workouts · 5 off days". */
export function countText(state: State, writes: Write[]): string {
  const parts: string[] = [];
  const plans = writes.flatMap((w) => (w.op === "add" ? [w.plan] : w.op === "revise" || w.op === "remove" ? [state.plans.find((p) => p.id === w.planId)] : []));
  if (plans.length) parts.push(plural(plans.length, plans.every((x) => x?.kind === "workout") ? "workout" : "plan item"));
  const count = (op: Write["op"]) => writes.filter((w) => w.op === op).length;
  if (count("setTarget")) parts.push(plural(count("setTarget"), "habit target"));
  if (count("saveEntry")) parts.push(plural(count("saveEntry"), "entry", "entries"));
  if (count("goalValue")) parts.push(plural(count("goalValue"), "goal value"));
  if (count("setOffDay")) parts.push(plural(count("setOffDay"), "off day"));
  if (count("pause")) parts.push("1 pause");
  return parts.join(" · ");
}

// ---- The person's own changes that touch several things at once ----

/**
 * Starting a program, "this and later weeks", an off day over unrecorded plans,
 * and starting or ending a pause. Each lists what it changes in a confirmation
 * sheet and applies whole on Confirm. They are not offers and never wait.
 */
export interface PersonChange {
  title: string;
  /** One short line, shown where the person commits. */
  note: string;
  writes: Write[];
  /** The toast once it is applied. */
  done: string;
  /** Ending a pause: the person can untick what they don't want back. */
  pick?: boolean;
}

/** "This and later weeks": the same edit on this workout and every later unrecorded one like it in its program. */
export function laterWeeksChange(state: State, planId: string, after: { title: string; work?: Work }): PersonChange | null {
  const plan = state.plans.find((p) => p.id === planId);
  if (!plan?.programId) return null;
  const program = state.programs.find((p) => p.id === plan.programId);
  const targets = state.plans.filter((p) => p.programId === plan.programId && p.title === plan.title && p.date >= plan.date && !p.outcome).sort((a, b) => a.date.localeCompare(b.date));
  return {
    title: "This and later weeks",
    note: `${plan.title} from week ${plan.programWeek} on. Recorded workouts in ${program?.name ?? "the program"} stay as they are.`,
    // Each line says what differs from that week's own targets, so a lighter week shows everything it would lose.
    writes: targets.map((p) => ({ op: "revise" as const, planId: p.id, after: { title: after.title, work: structuredClone(after.work) }, line: `${on(p)}: ${revisionText(state, after, p)}` })),
    done: `${plural(targets.length, "workout")} changed`,
  };
}

/** An off day over unrecorded plan items: they go, and the day is set aside. Null when nothing is planned, so no confirmation is needed. */
export function offDayChange(state: State, date: string): PersonChange | null {
  const plans = state.plans.filter((p) => p.date === date && !p.outcome);
  if (plans.length === 0) return null;
  return {
    title: `Off day on ${shortDate(date)}`,
    note: "Nothing is planned on an off day, and day habits aren't judged.",
    writes: [...plans.map((p) => ({ op: "remove" as const, planId: p.id, line: `Remove ${p.title}${weekLabel(p)}` })), { op: "setOffDay" as const, date, line: `Set ${shortDate(date)} aside as an off day` }],
    done: `${shortDate(date)} is an off day`,
  };
}

/** Starting a pause: every unrecorded plan item from the start date on goes; ones with outcomes stay. */
export function pauseChange(state: State, start: string): PersonChange {
  const plans = state.plans.filter((p) => p.date >= start && !p.outcome).sort((a, b) => a.date.localeCompare(b.date));
  return {
    title: `Pause from ${shortDate(start)}`,
    note: "Every day is an off day until you unpause. Recorded plans stay.",
    writes: [{ op: "pause", start, line: `Pause the season from ${shortDate(start)}` }, ...plans.map((p) => ({ op: "remove" as const, planId: p.id, line: `Remove ${on(p)}` }))],
    done: `Paused from ${shortDate(start)}`,
  };
}

/** Ends the open pause at once: the date given is the first day back. Ended before it began, nothing was ever paused. */
export function endPause(state: State, back: string): State {
  const pause = openPause(state);
  if (!pause) return state;
  const end = addDays(back, -1);
  return { ...state, pauses: end < pause.start ? state.pauses.filter((x) => x !== pause) : state.pauses.map((x) => (x === pause ? { ...x, end } : x)) };
}

/**
 * What ending the pause would put back, worked out from the open pause before
 * it ends. Each program picks up from the first workout the pause removed, on
 * that workout's weekday in the week after the first day back, keeping its week
 * numbers. Other plan items dated from the first day back come back unchanged;
 * ones inside the pause do not. Null when there is nothing to put back.
 */
export function resumeChange(state: State, back: string): PersonChange | null {
  const pause = openPause(state);
  if (!pause) return null;
  const removed = pause.removed;
  // Ended before it began: everything comes back as it was.
  const early = back <= pause.start;
  const copy = (p: PlanItem, date: string): PlanItem => ({ ...structuredClone(p), id: uid("p"), date, outcome: undefined });
  const writes: Write[] = [];
  const programIds = [...new Set(removed.flatMap((p) => (p.programId ? [p.programId] : [])))];
  for (const programId of programIds) {
    const mine = removed.filter((p) => p.programId === programId).sort((a, b) => a.date.localeCompare(b.date));
    const first = mine[0];
    const weekday = (fromISO(first.date).getDay() + 6) % 7;
    const shift = early ? 0 : Math.max(0, daysBetween(first.date, addDays(weekStart(back), 7 + weekday)));
    for (const p of mine) {
      const plan = copy(p, addDays(p.date, shift));
      writes.push({ op: "add", plan, line: on(plan) });
    }
  }
  for (const p of removed.filter((x) => !x.programId && (early || x.date >= back)).sort((a, b) => a.date.localeCompare(b.date))) {
    const plan = copy(p, p.date);
    writes.push({ op: "add", plan, line: on(plan) });
  }
  if (writes.length === 0) return null;
  return {
    title: "Put plans back",
    note: `Unpaused from ${shortDate(back)}. Programs pick up from the first workout the pause removed. Untick anything you don't want back.`,
    writes,
    done: "Plans put back",
    pick: true,
  };
}

/** Starting a program adds ordinary planned workouts, listed first. Null while a pause is open over any of them, or without a season. */
export function startProgramChange(state: State, programId: string, start: string): PersonChange | null {
  const program = state.programs.find((p) => p.id === programId);
  if (!program || !state.currentSeasonId) return null;
  // Nothing is planned inside the pause still open.
  if (program.slots.some((slot) => inOpenPause(state, addDays(start, (slot.week - 1) * 7 + slot.weekday)))) return null;
  const seasonId = state.currentSeasonId;
  const writes: Write[] = [];
  for (const slot of program.slots) {
    const tpl = state.templates.find((t) => t.id === slot.templateId);
    const date = addDays(start, (slot.week - 1) * 7 + slot.weekday);
    // A date that is an off day takes no plan items.
    if (!tpl || isOffDay(state, date)) continue;
    const plan: PlanItem = { id: uid("p"), date, seasonId, kind: "workout", title: tpl.name, activity: tpl.activity, work: structuredClone(tpl.work), programId: program.id, programWeek: slot.week };
    writes.push({ op: "add", plan, line: on(plan) });
  }
  return { title: `Start ${program.name}`, note: `Adds ${plural(writes.length, "planned workout")} from ${shortDate(start)}, each yours to edit.`, writes, done: `${program.name} started` };
}

// ---- Offers the simulated agent drafts on request ----

export const AGENT_REQUESTS = [
  { id: "travel", label: "I'm travelling next week" },
  { id: "rdl", label: "Swap deadlifts for Romanian deadlifts" },
] as const;

export type AgentRequest = (typeof AGENT_REQUESTS)[number]["id"];

/** An open offer for a set of writes, with what they touch counted now. */
export function draftOffer(state: State, title: string, writes: Write[]): Offer {
  return { id: uid("o"), title, writes, count: countText(state, writes), status: "open" };
}

/** A program-wide offer at the person's request. Null when nothing planned needs to change. */
export function requestedOffer(state: State, programId: string, request: AgentRequest, today: string): Offer | null {
  const upcoming = state.plans.filter((p) => p.programId === programId && p.date > today && !p.outcome).sort((a, b) => a.date.localeCompare(b.date));
  if (request === "travel") {
    const nextMon = addDays(weekStart(today), 7);
    // Everything unrecorded from Monday to Friday goes, and the days are set aside so day habits aren't judged while away.
    const days = Array.from({ length: 5 }, (_, i) => addDays(nextMon, i));
    const away = state.plans.filter((p) => days.includes(p.date) && !p.outcome).sort((a, b) => a.date.localeCompare(b.date));
    const free = days.filter((d) => !isOffDay(state, d));
    if (away.length === 0 && free.length === 0) return null;
    return draftOffer(state, "Clear next week for travel", [
      ...away.map((p) => ({ op: "remove" as const, planId: p.id, line: `Remove ${on(p)}` })),
      ...free.map((d) => ({ op: "setOffDay" as const, date: d, line: `Make ${shortDate(d)} an off day` })),
    ]);
  }
  const rdl: SetTarget[] = Array.from({ length: 3 }, () => ({ type: "working" as const, reps: { kind: "exact" as const, reps: 8 }, load: { kind: "absolute" as const, value: 135 }, restSec: 120 }));
  const affected = upcoming.filter((p) => p.work?.kind === "strength" && p.work.exercises.some((x) => x.exerciseId === "ex-deadlift"));
  if (affected.length === 0) return null;
  return draftOffer(
    state,
    "Swap deadlifts for Romanian deadlifts",
    affected.map((p) => ({
      op: "revise" as const,
      planId: p.id,
      after: { work: p.work?.kind === "strength" ? { ...p.work, exercises: p.work.exercises.map((x) => (x.exerciseId === "ex-deadlift" ? { exerciseId: "ex-rdl", sets: structuredClone(rdl) } : x)) } : p.work },
      line: `${on(p)}: Romanian deadlift 3 × 8 at 135 lb instead of deadlifts`,
    })),
  );
}
