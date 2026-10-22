import {
  type Activity,
  type Entry,
  type Exercise,
  type Goal,
  type OutcomeKind,
  type PlanItem,
  type PlanRevision,
  type Proposal,
  type Practice,
  type Profile,
  type Season,
  type Source,
  type State,
  type Turn,
  type UsualMeal,
  type WorkoutTemplate,
  inOpenPause,
  sampleState,
  uid,
} from "./domain";
import { applyProposal, endPause, setTarget, undoChange } from "./proposals";

/** An entry as a form supplies it, before it has an ID. */
export type EntryInput = Entry extends infer E ? (E extends Entry ? Omit<E, "id"> : never) : never;

export type Action =
  | { type: "saveEntry"; id?: string; entry: EntryInput }
  | { type: "deleteEntry"; id: string }
  | { type: "recordOutcome"; planId: string; kind: OutcomeKind; reason?: string; entry?: EntryInput; entryId?: string }
  | { type: "clearOutcome"; planId: string }
  | { type: "addPlan"; plan: Omit<PlanItem, "id" | "seasonId"> }
  | { type: "removePlan"; id: string }
  | { type: "toggleRest"; date: string }
  | { type: "setOffDay"; date: string; off: boolean }
  /** Ends the open pause at once; the date is the first day back. Not undoable. */
  | { type: "endPause"; date: string }
  | { type: "saveProgressionRule"; activity: Activity; text: string }
  | { type: "answerCheckIn"; practiceId: string; periodStart: string; answer: boolean | undefined; source: Source }
  | { type: "savePractice"; seasonId: string; goalId: string; practice: Practice }
  /** Ends the practice from today; earlier days and weeks keep it. */
  | { type: "removePractice"; seasonId: string; goalId: string; practiceId: string; today: string }
  | { type: "setPracticeTarget"; practiceId: string; value: number | undefined; from: string }
  | { type: "saveGoal"; seasonId: string; goal: Pick<Goal, "id" | "title" | "progression"> }
  /** Ends the goal, and so its practices, from today; earlier days and weeks keep them. */
  | { type: "removeGoal"; seasonId: string; goalId: string; today: string }
  | { type: "saveSeason"; id: string; name: string; start: string; end?: string }
  | { type: "startSeason"; name: string; start: string; end?: string }
  | { type: "setCurrentSeason"; id: string }
  | { type: "saveTemplate"; template: WorkoutTemplate }
  | { type: "saveProfile"; profile: Profile }
  | { type: "saveUsualMeal"; meal: UsualMeal }
  | { type: "saveExercise"; exercise: Exercise }
  | { type: "removeUsualMeal"; id: string }
  | { type: "updatePlan"; id: string; revision: PlanRevision }
  | { type: "addProposal"; proposal: Proposal }
  | { type: "applyProposal"; id: string; today: string; value?: number }
  | { type: "dismissProposal"; id: string }
  | { type: "undoChange"; id: string; today: string }
  | { type: "addTurns"; turns: Turn[] }
  | { type: "answerQuestion"; turnId: string; key: string; answer: string }
  | { type: "reset" };

function mapSeason(state: State, id: string, f: (s: Season) => Season): State {
  return { ...state, seasons: state.seasons.map((s) => (s.id === id ? f(s) : s)) };
}

function mapGoal(state: State, seasonId: string, goalId: string, f: (g: Goal) => Goal): State {
  return mapSeason(state, seasonId, (s) => ({ ...s, goals: s.goals.map((g) => (g.id === goalId ? f(g) : g)) }));
}

function upsertEntry(entries: Entry[], id: string, input: EntryInput): Entry[] {
  const next = { ...input, id } as Entry;
  return entries.some((e) => e.id === id) ? entries.map((e) => (e.id === id ? next : e)) : [...entries, next];
}

export function reducer(state: State, action: Action): State {
  switch (action.type) {
    case "saveEntry":
      return { ...state, entries: upsertEntry(state.entries, action.id ?? uid("e"), action.entry) };
    case "deleteEntry":
      return {
        ...state,
        entries: state.entries.filter((e) => e.id !== action.id),
        // A plan fulfilled by the deleted entry goes back to unrecorded.
        plans: state.plans.map((p) => (p.outcome?.entryId === action.id ? { ...p, outcome: undefined } : p)),
      };
    case "recordOutcome": {
      const plan = state.plans.find((p) => p.id === action.planId);
      if (!plan) return state;
      const existingId = plan.outcome?.entryId;
      let entries = state.entries;
      let entryId: string | undefined;
      if (action.kind === "skipped") {
        // Skipping records no entry; it discards one recorded earlier.
        if (existingId) entries = entries.filter((e) => e.id !== existingId);
      } else if (action.entry) {
        // Re-recording updates the linked entry rather than adding a duplicate.
        entryId = existingId ?? action.entryId ?? uid("e");
        entries = upsertEntry(entries, entryId, action.entry);
      } else if (action.entryId && entries.some((e) => e.id === action.entryId)) {
        // Links an entry already in the log, such as training on a rest day.
        entryId = action.entryId;
      }
      return {
        ...state,
        entries,
        plans: state.plans.map((p) => (p.id === plan.id ? { ...p, outcome: { kind: action.kind, reason: action.reason, entryId } } : p)),
      };
    }
    case "clearOutcome": {
      const plan = state.plans.find((p) => p.id === action.planId);
      // Training that replaced planned rest stays in the log: it happened either way.
      const eid = plan?.kind === "rest" ? undefined : plan?.outcome?.entryId;
      return {
        ...state,
        entries: eid ? state.entries.filter((e) => e.id !== eid) : state.entries,
        plans: state.plans.map((p) => (p.id === action.planId ? { ...p, outcome: undefined } : p)),
      };
    }
    case "addPlan": {
      if (!state.currentSeasonId || inOpenPause(state, action.plan.date)) return state;
      // A planned workout replaces unrecorded planned rest on its date; the two never share a date.
      const plans = action.plan.kind === "workout" ? state.plans.filter((p) => !(p.kind === "rest" && p.date === action.plan.date && !p.outcome)) : state.plans;
      return { ...state, plans: [...plans, { ...structuredClone(action.plan), id: uid("p"), seasonId: state.currentSeasonId }] };
    }
    case "removePlan":
      return { ...state, plans: state.plans.filter((p) => p.id !== action.id || p.outcome !== undefined) };
    case "toggleRest": {
      // Planned rest is a plan item: added here, or removed while it is unrecorded.
      const rest = state.plans.find((p) => p.kind === "rest" && p.date === action.date);
      if (rest) return rest.outcome ? state : { ...state, plans: state.plans.filter((p) => p.id !== rest.id) };
      if (!state.currentSeasonId || inOpenPause(state, action.date)) return state;
      return {
        ...state,
        plans: [...state.plans, { id: uid("p"), date: action.date, seasonId: state.currentSeasonId, kind: "rest", title: "Rest day" }],
        // Planned rest and an off day are different choices; picking one drops the other.
        offDays: state.offDays.filter((d) => d !== action.date),
      };
    }
    case "setOffDay":
      // Plan items on an off day, planned rest included, are cleared through a proposal first.
      return action.off ? { ...state, offDays: [...state.offDays.filter((d) => d !== action.date), action.date] } : { ...state, offDays: state.offDays.filter((d) => d !== action.date) };
    case "endPause":
      return endPause(state, action.date);
    case "saveProgressionRule": {
      const others = state.progressionRules.filter((r) => r.activity !== action.activity);
      const text = action.text.trim();
      return { ...state, progressionRules: text ? [...others, { activity: action.activity, text }] : others };
    }
    case "answerCheckIn": {
      const others = state.checkIns.filter((c) => !(c.practiceId === action.practiceId && c.periodStart === action.periodStart));
      if (action.answer === undefined) return { ...state, checkIns: others };
      return {
        ...state,
        checkIns: [...others, { practiceId: action.practiceId, periodStart: action.periodStart, answer: action.answer, source: action.source }],
      };
    }
    case "savePractice":
      return mapGoal(state, action.seasonId, action.goalId, (g) => ({
        ...g,
        practices: g.practices.some((p) => p.id === action.practice.id)
          ? g.practices.map((p) => (p.id === action.practice.id ? action.practice : p))
          : [...g.practices, action.practice],
      }));
    case "removePractice":
      return mapGoal(state, action.seasonId, action.goalId, (g) => ({ ...g, practices: g.practices.map((p) => (p.id === action.practiceId ? { ...p, ended: action.today } : p)) }));
    case "setPracticeTarget":
      return setTarget(state, action.practiceId, action.value, action.from);
    case "saveGoal":
      return mapSeason(state, action.seasonId, (s) => ({
        ...s,
        goals: s.goals.some((g) => g.id === action.goal.id)
          ? s.goals.map((g) => (g.id === action.goal.id ? { ...g, title: action.goal.title, progression: action.goal.progression } : g))
          : [...s.goals, { ...action.goal, practices: [] }],
      }));
    case "removeGoal":
      return mapGoal(state, action.seasonId, action.goalId, (g) => ({ ...g, ended: action.today }));
    case "saveSeason":
      return mapSeason(state, action.id, (s) => ({ ...s, name: action.name, start: action.start, end: action.end }));
    case "startSeason": {
      const season: Season = { id: uid("season"), name: action.name, start: action.start, end: action.end, goals: [] };
      return { ...state, seasons: [...state.seasons, season], currentSeasonId: season.id };
    }
    case "setCurrentSeason":
      return { ...state, currentSeasonId: action.id };
    case "saveTemplate": {
      const exists = state.templates.some((t) => t.id === action.template.id);
      return {
        ...state,
        templates: exists ? state.templates.map((t) => (t.id === action.template.id ? action.template : t)) : [...state.templates, action.template],
      };
    }
    case "saveProfile":
      return { ...state, profile: action.profile };
    case "saveUsualMeal": {
      const exists = state.usualMeals.some((m) => m.id === action.meal.id);
      return { ...state, usualMeals: exists ? state.usualMeals.map((m) => (m.id === action.meal.id ? action.meal : m)) : [...state.usualMeals, action.meal] };
    }
    case "saveExercise": {
      const exists = state.exercises.some((x) => x.id === action.exercise.id);
      return { ...state, exercises: exists ? state.exercises.map((x) => (x.id === action.exercise.id ? action.exercise : x)) : [...state.exercises, action.exercise] };
    }
    case "removeUsualMeal":
      return { ...state, usualMeals: state.usualMeals.filter((m) => m.id !== action.id) };
    case "updatePlan":
      // A single workout is edited directly, while it is still unrecorded.
      if (action.revision.date && inOpenPause(state, action.revision.date)) return state;
      return { ...state, plans: state.plans.map((p) => (p.id === action.id && !p.outcome ? { ...p, ...structuredClone(action.revision) } : p)) };
    case "addProposal":
      return { ...state, proposals: [...state.proposals, action.proposal] };
    case "applyProposal":
      return applyProposal(state, action.id, action.today, action.value);
    case "dismissProposal":
      // A dismissed proposal changes nothing.
      return { ...state, proposals: state.proposals.map((x) => (x.id === action.id ? { ...x, status: "dismissed" as const } : x)) };
    case "undoChange":
      return undoChange(state, action.id, action.today);
    case "addTurns":
      return { ...state, conversation: [...state.conversation, ...action.turns] };
    case "answerQuestion":
      return {
        ...state,
        conversation: state.conversation.map((t) =>
          t.id !== action.turnId
            ? t
            : { ...t, tools: t.tools?.map((c) => (c.tool === "ask_clarifying_question" && c.key === action.key ? { ...c, answer: action.answer } : c)) },
        ),
      };
    case "reset":
      return sampleState();
  }
}
