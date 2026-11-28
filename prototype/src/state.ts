import {
  type Activity,
  type Entry,
  type Exercise,
  type AgentMode,
  type EntryInput,
  type Goal,
  type GoalValue,
  type OutcomeKind,
  type PlanItem,
  type PlanRevision,
  type Offer,
  type Habit,
  type Profile,
  type Season,
  type System,
  type Source,
  type State,
  type Turn,
  type UsualMeal,
  type WorkoutTemplate,
  type Write,
  inOpenPause,
  sampleState,
  uid,
} from "./domain";
import { applyOffer, applyWrites, endPause, setTarget } from "./offers";

export type { EntryInput };

export type Action =
  | { type: "saveEntry"; id?: string; entry: EntryInput }
  | { type: "deleteEntry"; id: string }
  | { type: "recordOutcome"; planId: string; kind: OutcomeKind; reason?: string; entry?: EntryInput; entryId?: string }
  | { type: "clearOutcome"; planId: string }
  | { type: "addPlan"; plan: Omit<PlanItem, "id" | "seasonId"> }
  | { type: "removePlan"; id: string }
  | { type: "toggleRest"; date: string }
  | { type: "setOffDay"; date: string; off: boolean }
  /** Ends the open pause at once; the date is the first day back. */
  | { type: "endPause"; date: string }
  | { type: "saveProgressionRule"; activity: Activity; text: string }
  | { type: "answerCheckIn"; habitId: string; periodStart: string; answer: boolean | undefined; source: Source }
  | { type: "saveHabit"; systemId: string; habit: Habit }
  /** Ends the habit from today; earlier days and weeks keep it. */
  | { type: "removeHabit"; habitId: string; today: string }
  | { type: "setHabitTarget"; habitId: string; value: number | undefined; from: string }
  /** A new goal arrives whole, with its kind, what it reads and its first system: none of those change afterwards. */
  | { type: "addGoal"; seasonId: string; goal: Goal }
  /** Only the wording can change; to change the kind, what it reads, its threshold or its end date, remove the goal and add another. */
  | { type: "saveGoal"; goalId: string; title: string; identity?: string }
  /** A value for a goal that reads goal values. One per date: entering it again replaces it. */
  | { type: "saveGoalValue"; goalId: string; value: GoalValue; replaces?: string }
  | { type: "removeGoalValue"; goalId: string; on: string }
  /** Ends the goal, and so its systems and habits, from today; earlier days and weeks keep them. */
  | { type: "removeGoal"; goalId: string; today: string }
  | { type: "saveSystem"; goalId: string; system: Pick<System, "id" | "title" | "whenWhere" | "progression"> }
  /** Ends the system, and so its habits, from today. */
  | { type: "removeSystem"; systemId: string; today: string }
  | { type: "saveSeason"; id: string; name: string; start: string; end?: string }
  | { type: "startSeason"; name: string; start: string; end?: string }
  | { type: "setCurrentSeason"; id: string }
  | { type: "saveTemplate"; template: WorkoutTemplate }
  | { type: "saveProfile"; profile: Profile }
  | { type: "saveUsualMeal"; meal: UsualMeal }
  | { type: "saveExercise"; exercise: Exercise }
  | { type: "removeUsualMeal"; id: string }
  | { type: "updatePlan"; id: string; revision: PlanRevision }
  | { type: "addOffer"; offer: Offer }
  /** The person's yes: every write applies, or none does and the offer says which line was refused. */
  | { type: "applyOffer"; id: string; today: string }
  /** Not now: nothing changes and the offer closes. */
  | { type: "declineOffer"; id: string }
  /** The person's own multi-item change, confirmed in its sheet: whole or not at all. */
  | { type: "applyChange"; writes: Write[]; today: string }
  | { type: "setAgentMode"; mode: AgentMode }
  | { type: "addTurns"; turns: Turn[] }
  | { type: "answerQuestion"; turnId: string; key: string; answer: string }
  /** The key itself is shown once by the screen that created it; only its name and date are kept. */
  | { type: "createApiKey"; id: string; name: string; created: string }
  | { type: "revokeApiKey"; id: string }
  | { type: "reset" };

function mapSeason(state: State, id: string, f: (s: Season) => Season): State {
  return { ...state, seasons: state.seasons.map((s) => (s.id === id ? f(s) : s)) };
}

function mapGoal(state: State, goalId: string, f: (g: Goal) => Goal): State {
  return { ...state, seasons: state.seasons.map((s) => ({ ...s, goals: s.goals.map((g) => (g.id === goalId ? f(g) : g)) })) };
}

function mapSystems(state: State, f: (sys: System) => System): State {
  return { ...state, seasons: state.seasons.map((s) => ({ ...s, goals: s.goals.map((g) => ({ ...g, systems: g.systems.map(f) })) })) };
}

/** Soft-deletes entries: they leave the log but are kept. A plan item one fulfilled becomes unrecorded again. */
function softDelete(state: State, ids: string[]): State {
  if (ids.length === 0) return state;
  return {
    ...state,
    entries: state.entries.filter((e) => !ids.includes(e.id)),
    deletedEntries: [...state.deletedEntries, ...state.entries.filter((e) => ids.includes(e.id))],
    plans: state.plans.map((p) => (p.outcome?.entryId && ids.includes(p.outcome.entryId) ? { ...p, outcome: undefined } : p)),
  };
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
      // A plan fulfilled by the deleted entry goes back to unrecorded.
      return softDelete(state, [action.id]);
    case "recordOutcome": {
      const plan = state.plans.find((p) => p.id === action.planId);
      if (!plan) return state;
      const existingId = plan.outcome?.entryId;
      const base = action.kind === "skipped" && existingId ? softDelete(state, [existingId]) : state;
      let entries = base.entries;
      let entryId: string | undefined;
      if (action.kind === "skipped") {
        // Skipping records no entry; it soft-deletes one recorded earlier.
      } else if (action.entry) {
        // Re-recording updates the linked entry rather than adding a duplicate.
        entryId = existingId ?? action.entryId ?? uid("e");
        entries = upsertEntry(entries, entryId, action.entry);
      } else if (action.entryId && entries.some((e) => e.id === action.entryId)) {
        // Links an entry already in the log, such as training on a rest day.
        entryId = action.entryId;
      }
      return {
        ...base,
        entries,
        plans: base.plans.map((p) => (p.id === plan.id ? { ...p, outcome: { kind: action.kind, reason: action.reason, entryId } } : p)),
      };
    }
    case "clearOutcome": {
      const plan = state.plans.find((p) => p.id === action.planId);
      // Training that replaced planned rest stays in the log: it happened either way.
      const eid = plan?.kind === "rest" ? undefined : plan?.outcome?.entryId;
      const next = eid ? softDelete(state, [eid]) : state;
      return { ...next, plans: next.plans.map((p) => (p.id === action.planId ? { ...p, outcome: undefined } : p)) };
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
      // Unrecorded plan items on the date are removed first, in the same confirmed change.
      return action.off ? { ...state, offDays: [...state.offDays.filter((d) => d !== action.date), action.date] } : { ...state, offDays: state.offDays.filter((d) => d !== action.date) };
    case "endPause":
      return endPause(state, action.date);
    case "saveProgressionRule": {
      const others = state.progressionRules.filter((r) => r.activity !== action.activity);
      const text = action.text.trim();
      return { ...state, progressionRules: text ? [...others, { activity: action.activity, text }] : others };
    }
    case "answerCheckIn": {
      const others = state.checkIns.filter((c) => !(c.habitId === action.habitId && c.periodStart === action.periodStart));
      if (action.answer === undefined) return { ...state, checkIns: others };
      return {
        ...state,
        checkIns: [...others, { habitId: action.habitId, periodStart: action.periodStart, answer: action.answer, source: action.source }],
      };
    }
    case "saveHabit":
      return mapSystems(state, (sys) =>
        sys.habits.some((h) => h.id === action.habit.id)
          ? { ...sys, habits: sys.habits.map((h) => (h.id === action.habit.id ? action.habit : h)) }
          : sys.id === action.systemId
            ? { ...sys, habits: [...sys.habits, action.habit] }
            : sys,
      );
    case "removeHabit":
      return mapSystems(state, (sys) => ({ ...sys, habits: sys.habits.map((h) => (h.id === action.habitId ? { ...h, ended: action.today } : h)) }));
    case "setHabitTarget":
      return setTarget(state, action.habitId, action.value, action.from);
    case "addGoal":
      return mapSeason(state, action.seasonId, (s) => ({ ...s, goals: [...s.goals, action.goal] }));
    case "saveGoal":
      return mapGoal(state, action.goalId, (g) => ({ ...g, title: action.title, identity: action.identity }));
    case "saveGoalValue":
      // Only a goal that reads goal values takes them; a status read from the log has no write path.
      return mapGoal(state, action.goalId, (g) =>
        g.reads.from !== "goalValues"
          ? g
          : { ...g, values: [...g.values.filter((x) => x.on !== action.value.on && x.on !== action.replaces), action.value].sort((x, y) => x.on.localeCompare(y.on)) },
      );
    case "removeGoalValue":
      return mapGoal(state, action.goalId, (g) => ({ ...g, values: g.values.filter((x) => x.on !== action.on) }));
    case "removeGoal":
      return mapGoal(state, action.goalId, (g) => ({ ...g, ended: action.today }));
    case "saveSystem":
      return mapGoal(state, action.goalId, (g) => ({
        ...g,
        systems: g.systems.some((sys) => sys.id === action.system.id)
          ? g.systems.map((sys) => (sys.id === action.system.id ? { ...sys, ...action.system } : sys))
          : [...g.systems, { ...action.system, habits: [] }],
      }));
    case "removeSystem":
      return mapSystems(state, (sys) => (sys.id === action.systemId ? { ...sys, ended: action.today } : sys));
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
    case "addOffer":
      return { ...state, offers: [...state.offers, action.offer] };
    case "applyOffer":
      return applyOffer(state, action.id, action.today);
    case "declineOffer":
      return { ...state, offers: state.offers.map((o) => (o.id === action.id && o.status === "open" ? { ...o, status: "notNow" as const } : o)) };
    case "applyChange": {
      const result = applyWrites(state, action.writes, action.today);
      return result.ok ? result.state : state;
    }
    case "setAgentMode":
      return { ...state, agentMode: action.mode };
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
    case "createApiKey":
      return { ...state, apiKeys: [...state.apiKeys, { id: action.id, name: action.name, created: action.created }] };
    case "revokeApiKey":
      return { ...state, apiKeys: state.apiKeys.filter((k) => k.id !== action.id) };
    case "reset":
      return sampleState();
  }
}
