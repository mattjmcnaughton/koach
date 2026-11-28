// The simulated agent: deterministic keyword matching in the browser, standing
// in for the built-in agent or an external agent. It works only through the
// tools below, which mirror what the API and MCP server will offer. In Apply
// directly it records what the person asks it to record and offers everything
// else; Ask first turns every write into an offer; Read only refuses them all.
import {
  type Activity,
  type AgentTool,
  type Entry,
  type Goal,
  type Offer,
  type PlanItem,
  type State,
  type ToolCall,
  type Turn,
  type Write,
  BUILT_IN_AGENT,
  MEASUREMENTS,
  OUTCOME_LABELS,
  activityLabel,
  appliesOn,
  entryTitle,
  isOffDay,
  shortDate,
  uid,
  weekStart,
  addDays,
} from "./domain";
import { type AgentReply, mealNutrition, mentionsFood, recognizeUsualMeal, simulateAgent } from "./food";
import { allHabits, estimateCalories, targetChangeOn, targetPhrase } from "./habits";
import { countText, draftOffer, requestedOffer } from "./offers";
import type { Action, EntryInput } from "./state";

export const AGENT_TOOLS: { id: AgentTool; label: string; description: string }[] = [
  { id: "read_log", label: "Read the log", description: "Entries over a span of dates: training, meals, drinks, measurements and reflections." },
  { id: "read_plans", label: "Read plans", description: "Plan items, programs and their outcomes." },
  { id: "read_season", label: "Read the season", description: "Goals, systems, habits and their targets." },
  { id: "read_profile", label: "Read the profile", description: "The steady facts calorie math needs." },
  { id: "read_weather", label: "Read the weather", description: "The forecast for your home location, for plans that depend on it." },
  { id: "record_entry", label: "Record an entry", description: "Any kind of entry, but only what you ask it to record. It takes effect at once with the agent as source; edit or delete it any time." },
  { id: "record_goal_value", label: "Record a goal value", description: "A dated number for a goal that reads goal values, only when you ask." },
  { id: "ask_clarifying_question", label: "Ask a clarifying question", description: "Only when the answer would materially change an estimate." },
  { id: "offer_changes", label: "Offer changes", description: "Any change to plans, programs or targets, and anything it starts on its own. Nothing changes until you apply it." },
];

/** Tappable requests that make the demo easy to drive. */
export function starters(state: State, today: string): string[] {
  const calories = calorieHabit(state, today);
  const target = calories ? targetChangeOn(calories, today)?.value : undefined;
  return [
    "Chicken burrito bowl, extra rice",
    "Rode 45 minutes, 12 miles",
    "Weighed 171.8 this morning",
    "8,400 steps today",
    "A latte",
    "Feeling tired and a bit sore today",
    ...(goalValueIn(state, today, HEART_RATE_STARTER.toLowerCase()) ? [HEART_RATE_STARTER] : []),
    "What should I squat next?",
    "I'm travelling next week",
    "Swap deadlifts for Romanian deadlifts",
    target ? `Why is my calorie target ${target.toLocaleString()}?` : "Why is my calorie target what it is?",
  ];
}

const HEART_RATE_STARTER = "Resting heart rate was 57 this morning";

export function turnForEntry(state: State, entryId: string): Turn | undefined {
  return state.conversation.find((t) => t.tools?.some((c) => c.tool === "record_entry" && c.entryId === entryId));
}

/** The meal-sheet and the conversation share this: describe a meal, get portions or a clarifying question. */
export function estimateMeal(state: State, text: string, answers: Record<string, number>): AgentReply {
  return simulateAgent(text, state.usualMeals, answers);
}

// ---- Talking to the agent ----

type Dispatch = (action: Action) => void;

const nowTime = () => new Date().toTimeString().slice(0, 5);

function run(state: State, dispatch: Dispatch, person: Turn, reply: Reply) {
  const allowed = gate(state, reply);
  for (const a of allowed.actions) dispatch(a);
  dispatch({ type: "addTurns", turns: [person, allowed.turn] });
}

const isRecord = (a: Action) => a.type === "saveEntry" || a.type === "recordOutcome" || a.type === "saveGoalValue";

/**
 * The agent mode, enforced on every write whatever the agent meant to do. Apply
 * directly lets a reply through. Read only refuses its writes, offers included,
 * and says so. Ask first turns what would have been recorded into an offer.
 */
function gate(state: State, reply: Reply): Reply {
  if (state.agentMode === "applyDirectly") return reply;
  const tools = reply.turn.tools ?? [];
  const records = reply.actions.filter(isRecord);
  if (state.agentMode === "readOnly") {
    // A clarifying question only ever leads to a write, so it isn't asked either.
    const asks = tools.some((c) => c.tool === "ask_clarifying_question");
    if (reply.actions.length === 0 && !asks) return reply;
    const text =
      records.length > 0 || asks
        ? "The agent mode is Read only, so I haven't recorded that. Record it by hand, or change the mode in You."
        : "The agent mode is Read only, so I can't offer changes. Make the change by hand, or change the mode in You.";
    return { turn: { ...reply.turn, tools: tools.filter((c) => c.tool.startsWith("read_")), text }, actions: [] };
  }
  if (records.length === 0) return reply;
  const calls = tools.filter((c): c is Extract<ToolCall, { tool: "record_entry" | "record_goal_value" }> => c.tool === "record_entry" || c.tool === "record_goal_value");
  const writes = records.flatMap((a, i): Write[] => {
    const summary = calls[i]?.summary ?? "an entry";
    if (a.type === "saveGoalValue") return [{ op: "goalValue", goalId: a.goalId, value: a.value, line: `Record ${summary}` }];
    if (a.type === "recordOutcome" && a.entry && a.entryId) {
      const plan = state.plans.find((p) => p.id === a.planId);
      return [{ op: "saveEntry", entryId: a.entryId, entry: a.entry, planId: a.planId, line: `Add to the log: ${summary}, and mark ${plan?.title ?? "its plan"} done` }];
    }
    if (a.type !== "saveEntry" || !a.id) return [];
    return [{ op: "saveEntry", entryId: a.id, entry: a.entry, line: `${state.entries.some((e) => e.id === a.id) ? "Update the log" : "Add to the log"}: ${summary}` }];
  });
  const offered = draftOffer(state, writes.length === 1 ? "Record it" : `Record ${writes.length} things`, writes);
  const { call, action } = offerCall(offered, { mode: "Ask first", writes: countText(state, writes) });
  return {
    turn: { ...reply.turn, tools: [...tools.filter((c) => c.tool !== "record_entry" && c.tool !== "record_goal_value"), call], text: "The agent mode is Ask first, so nothing is recorded until you say yes." },
    actions: [...reply.actions.filter((a) => !isRecord(a)), action],
  };
}


export function converse(state: State, today: string, dispatch: Dispatch, text: string) {
  const person: Turn = { id: uid("t"), date: today, time: nowTime(), from: "you", text };
  run(state, dispatch, person, respond(state, today, text));
}

/**
 * The person attaches a photo of a meal. The simulated agent "sees" a fixed
 * plate; a real one reads the photo with a vision model. The photo is used for
 * the estimate and not kept.
 */
export function conversePhoto(state: State, today: string, dispatch: Dispatch, caption = "") {
  const person: Turn = { id: uid("t"), date: today, time: nowTime(), from: "you", text: caption.trim() || undefined, photo: true };
  const seen = `Grilled chicken, rice and broccoli${caption.trim() ? `, ${caption.trim()}` : ""}`;
  const r = respond(state, today, seen);
  const lead = "From your photo: grilled chicken, rice and broccoli. The photo isn't kept.";
  run(state, dispatch, person, { ...r, turn: { ...r.turn, text: r.turn.text ? `${lead}\n\n${r.turn.text}` : lead } });
}

/** The person taps an option on a clarifying question; the agent carries on with the original request. */
export function answerQuestion(state: State, today: string, dispatch: Dispatch, turnId: string, call: Extract<ToolCall, { tool: "ask_clarifying_question" }>, index: number) {
  const option = call.options[index];
  dispatch({ type: "answerQuestion", turnId, key: call.key, answer: option.label });
  const person: Turn = { id: uid("t"), date: today, time: nowTime(), from: "you", text: option.label };
  run(state, dispatch, person, respond(state, today, call.about, { ...call.answers, [call.key]: option.value }));
}

interface Reply {
  turn: Turn;
  actions: Action[];
}

/** The agent's reply to a request, and what it does (recording or offering) as actions. Mode-blind: the gate decides what is allowed. */
export function respond(state: State, today: string, text: string, answers: Record<string, number> = {}): Reply {
  const t = text.toLowerCase().trim();
  const ctx: Ctx = { state, today, text, t, answers, time: nowTime() };
  if (/calorie/.test(t) && /\b(suggest|update|change|lower|raise|new|adjust)\b/.test(t)) return suggestCalorieTarget(ctx);
  if (/calorie/.test(t)) return explainCalories(ctx);
  if (/\b(travel|travelling|traveling|away|trip|holiday|vacation)\b/.test(t)) return programRequest(ctx, "travel");
  if (/\b(swap|replace|instead)\b/.test(t)) return /deadlift/.test(t) ? programRequest(ctx, "rdl") : say(ctx, "In this prototype I can only swap deadlifts for Romanian deadlifts. Ask for that and I'll offer it.");
  if (/^(yes|yep|yeah|ok|okay|sure|do it|go ahead|apply|please do|sounds good)\b/.test(t)) return confirm(ctx);
  if (/\b(progress|progression|next weights?|squat next|lift next|next squat)\b/.test(t)) return progressionRequest(ctx);
  const measured = measurementIn(t);
  if (measured) return recordMeasurement(ctx, measured);
  if (/\b(feel|feeling|felt|reflection)\b/.test(t)) return recordReflection(ctx);
  const drink = DRINKS.find((d) => d.words.some((w) => new RegExp(`\\b${w}`).test(t)));
  if (drink && !mentionsFood(t)) return recordDrink(ctx, drink);
  if (TRAINING.some((x) => x.re.test(t))) return recordTraining(ctx);
  const valued = goalValueIn(state, today, t);
  if (valued) return recordGoalValue(ctx, valued);
  if (/\b(sore|tired|stressed|exhausted|drained)\b/.test(t)) return recordReflection(ctx);
  if (mentionsFood(t) || recognizeUsualMeal(t, state.usualMeals) || /\b(ate|eat|breakfast|lunch|dinner|snack|meal)\b/.test(t)) return recordMeal(ctx);
  return say(
    ctx,
    "I can't do that in this prototype yet. I can record a meal (or a photo of one), a drink, training, steps, weight, sleep, a goal value or how you feel; suggest your next loads from your progression rules; offer program changes, such as clearing a week for travel or swapping an exercise; and explain your calorie target.",
  );
}

interface Ctx {
  state: State;
  today: string;
  text: string;
  t: string;
  answers: Record<string, number>;
  time: string;
}

function reply(ctx: Ctx, turn: Partial<Turn>, actions: Action[] = []): Reply {
  return { turn: { id: uid("t"), date: ctx.today, time: ctx.time, from: "agent", ...turn }, actions };
}

const say = (ctx: Ctx, text: string) => reply(ctx, { text });

function record(ctx: Ctx, entry: EntryInput, summary: string, input: Record<string, string>): { call: ToolCall; action: Action } {
  const id = uid("e");
  return { call: { tool: "record_entry", summary, input, entryId: id }, action: { type: "saveEntry", id, entry: { ...entry, agent: BUILT_IN_AGENT } } };
}

function ask(ctx: Ctx, key: string, question: string, options: { label: string; value: number }[]): Reply {
  return reply(ctx, { tools: [{ tool: "ask_clarifying_question", key, question, options, about: ctx.text, answers: ctx.answers }] });
}

function offerCall(offered: Offer, input: Record<string, string>): { call: ToolCall; action: Action } {
  return { call: { tool: "offer_changes", offerId: offered.id, input }, action: { type: "addOffer", offer: offered } };
}

/** The request in the person's words, tidied into an entry description. */
function describe(text: string): string {
  const d = text
    .trim()
    .replace(/^(please\s+)?(log|record|add)\s+(a\s+|my\s+)?(meal|drink)?:?\s*/i, "")
    .replace(/^(i\s+)?(just\s+)?(had|ate|drank)\s+/i, "")
    .replace(/\s+for\s+(breakfast|lunch|dinner|a snack)\.?$/i, "")
    .replace(/[.!]+$/, "");
  return d.charAt(0).toUpperCase() + d.slice(1);
}

// ---- Recording ----

function recordMeal(ctx: Ctx): Reply {
  const r = estimateMeal(ctx.state, ctx.text, ctx.answers);
  if (r.kind === "question") return ask(ctx, r.key, r.question, r.options.map((o) => ({ label: o.label, value: o.factor })));
  const usual = ctx.state.usualMeals.find((u) => u.id === r.usualMealId);
  const entry: EntryInput = { kind: "meal", date: ctx.today, time: ctx.time, source: "agent", description: describe(ctx.text), portions: r.portions, usualMealId: r.usualMealId };
  const n = mealNutrition({ ...entry, id: "" } as Extract<Entry, { kind: "meal" }>);
  const kcal = n.values.calories === undefined ? "" : ` · ${n.estimated.includes("calories") ? "≈ " : ""}${n.values.calories.toLocaleString()} kcal`;
  const input: Record<string, string> = { kind: "meal", portions: String(r.portions.length) };
  if (usual) input["usual meal"] = usual.name;
  if (ctx.answers.rice !== undefined) input.rice = `× ${ctx.answers.rice}`;
  const { call, action } = record(ctx, entry, `Meal · ${entry.description}${kcal}`, input);
  return reply(ctx, { tools: [call], text: `Recorded. ${r.note}` }, [action]);
}

/** "500 ml", "1.5 l", "two glasses", "a bottle". */
function volumeIn(t: string): number | undefined {
  const ml = t.match(/(\d+(?:\.\d+)?)\s*(ml|millilit)/);
  if (ml) return Number(ml[1]);
  const l = t.match(/(\d+(?:\.\d+)?)\s*(l|litres?|liters?)\b/);
  if (l) return Number(l[1]) * 1000;
  const count = (word: string) => {
    const m = t.match(new RegExp(`(\\d+|a|one|two|three)\\s+${word}`));
    if (!m) return t.includes(word) ? 1 : 0;
    return { a: 1, one: 1, two: 2, three: 3 }[m[1]] ?? Number(m[1]);
  };
  if (t.includes("glass")) return count("glass") * 250;
  if (t.includes("bottle")) return count("bottle") * 500;
  return undefined;
}

const DRINKS: { words: string[]; what: string; ml: number; kcal: number }[] = [
  // Plain water has no calories: a known zero, not an estimate.
  { words: ["water"], what: "Water", ml: 250, kcal: 0 },
  { words: ["latte", "cappuccino", "flat white"], what: "Latte", ml: 350, kcal: 190 },
  { words: ["coffee", "espresso"], what: "Coffee", ml: 250, kcal: 5 },
  { words: ["tea"], what: "Tea", ml: 250, kcal: 2 },
  { words: ["kombucha"], what: "Kombucha", ml: 330, kcal: 50 },
  { words: ["beer", "pint"], what: "Beer", ml: 470, kcal: 200 },
  { words: ["wine"], what: "Glass of wine", ml: 150, kcal: 125 },
  { words: ["juice"], what: "Orange juice", ml: 250, kcal: 110 },
  { words: ["soda", "coke", "cola"], what: "Soda", ml: 355, kcal: 140 },
];

function recordDrink(ctx: Ctx, d: (typeof DRINKS)[number]): Reply {
  const given = volumeIn(ctx.t);
  const ml = given ?? d.ml;
  const kcal = Math.round((d.kcal * ml) / d.ml);
  const estimates = [...(given === undefined ? ["volumeMl"] : []), ...(kcal > 0 ? ["calories"] : [])];
  const entry: EntryInput = {
    kind: "drink",
    date: ctx.today,
    time: ctx.time,
    source: "agent",
    what: d.what,
    volumeMl: ml,
    calories: kcal,
    estimates: estimates.length ? estimates : undefined,
  };
  const { call, action } = record(ctx, entry, `Drink · ${d.what} · ${kcal > 0 ? "≈ " : ""}${kcal} kcal`, { kind: "drink", what: d.what, volume: `${given === undefined ? "≈ " : ""}${ml} ml` });
  const guessed = [kcal > 0 && "calories", given === undefined && "amount"].filter(Boolean).join(" and ");
  return reply(ctx, { tools: [call], text: guessed ? `Recorded. The ${guessed} ${guessed.includes(" and ") ? "are" : "is"} my estimate (≈); change ${guessed.includes(" and ") ? "either" : "it"} with Edit.` : "Recorded." }, [action]);
}

const TRAINING: { re: RegExp; activity: Activity }[] = [
  { re: /\b(rode|ride|riding|bike|biked|cycled|cycling)\b/, activity: "ride" },
  { re: /\b(ran|run|running|jog|jogged)\b/, activity: "run" },
  { re: /\b(rucked|ruck|rucking)\b/, activity: "ruck" },
  { re: /\b(walked|walk|walking|hike|hiked)\b/, activity: "walk" },
  { re: /\b(lifted|lifting|strength|squats?|bench|deadlifts?|gym|workout|trained)\b/, activity: "strength" },
];

function recordTraining(ctx: Ctx): Reply {
  const { t, state, today } = ctx;
  const activity = TRAINING.find((x) => x.re.test(t))?.activity ?? "other";
  const min = t.match(/(\d+)\s*(min|mins|minutes)\b/);
  const hr = t.match(/(\d+(?:\.\d+)?)\s*(h|hr|hrs|hours?)\b/);
  const mi = t.match(/(\d+(?:\.\d+)?)\s*(mi|miles?)\b/);
  const km = t.match(/(\d+(?:\.\d+)?)\s*(km|kilomet)/);
  const durationMin = min ? Number(min[1]) : hr ? Math.round(Number(hr[1]) * 60) : undefined;
  const distanceMi = mi ? Number(mi[1]) : km ? Math.round(Number(km[1]) * 0.621 * 10) / 10 : undefined;
  const todays = state.plans.filter((p) => p.date === today);
  const planned = todays.find((p) => p.kind === "workout" && p.activity === activity && !p.outcome);
  const read: ToolCall = {
    tool: "read_plans",
    summary: "today's plans",
    input: { date: shortDate(today) },
    read: todays.length ? todays.map((p: PlanItem) => `${p.title}${p.outcome ? ` (${OUTCOME_LABELS[p.outcome.kind].toLowerCase()})` : " (not recorded)"}`) : ["Nothing planned today"],
  };
  // Training on a day with planned rest: the reply offers to mark it replaced in one tap, never assumed.
  const rest = planned ? undefined : todays.find((p) => p.kind === "rest" && !p.outcome);
  const entry: EntryInput = { kind: "training", date: today, time: ctx.time, source: "agent", agent: BUILT_IN_AGENT, name: planned?.title ?? activityLabel(activity), activity, durationMin, distanceMi, exercises: [] };
  const id = uid("e");
  const detail = [durationMin && `${durationMin} min`, distanceMi && `${distanceMi} mi`].filter(Boolean).join(", ");
  const input: Record<string, string> = { kind: "training", activity: activityLabel(activity) };
  if (durationMin) input.duration = `${durationMin} min`;
  if (distanceMi) input.distance = `${distanceMi} mi`;
  if (planned) input.fulfils = `${planned.title} (today's plan)`;
  const call: ToolCall = { tool: "record_entry", summary: `Training · ${entry.name}${detail ? ` · ${detail}` : ""}`, input, entryId: id, planId: planned?.id, restId: rest?.id };
  // What the person did is what they asked to record; it fulfils today's matching plan.
  const action: Action = planned ? { type: "recordOutcome", planId: planned.id, kind: "done", entry, entryId: id } : { type: "saveEntry", id, entry };
  const text = rest
    ? "Recorded. You had rest planned today; I've left it as it is."
    : planned
    ? `Recorded, and marked today's ${planned.title} done. Deleting the entry puts the plan back to not recorded.${activity === "strength" ? " Add your sets with Edit when you have a moment." : ""}`
    : `Recorded. Nothing like it was planned today, so it stands on its own in the log.`;
  return reply(ctx, { tools: [read, call], text }, [action]);
}

type Measured = { name: "steps" | "weight" | "sleep"; value: number };

/** "8,400 steps", "weighed 171.8", "slept 7.5 hours". */
function measurementIn(t: string): Measured | undefined {
  const steps = t.match(/(\d[\d,]*)\s*steps\b/);
  if (steps) return { name: "steps", value: Number(steps[1].replace(/,/g, "")) };
  const weight = t.match(/\b(weigh|weighed|weight|weigh-in)\b\D*(\d{2,3}(?:\.\d)?)/);
  if (weight) return { name: "weight", value: Number(weight[2]) };
  const sleep = t.match(/\bslept\D*(\d+(?:\.\d+)?)\s*(h|hrs?|hours?)\b/);
  if (sleep) return { name: "sleep", value: Number(sleep[1]) };
  return undefined;
}

function recordMeasurement(ctx: Ctx, m: Measured): Reply {
  const unit = MEASUREMENTS[m.name].unit;
  const entry: EntryInput = { kind: "measurement", date: ctx.today, time: ctx.time, source: "agent", name: m.name, value: m.value };
  const summary = `Measurement · ${MEASUREMENTS[m.name].label} · ${m.value.toLocaleString()} ${unit}`;
  const input = { kind: "measurement", name: m.name, value: `${m.value} ${unit}` };
  // Steps and sleep are a day's total, so a new number updates today's entry instead of adding to it.
  const existing = m.name !== "weight" ? ctx.state.entries.find((e) => e.date === ctx.today && e.kind === "measurement" && e.name === m.name) : undefined;
  if (existing) {
    const call: ToolCall = { tool: "record_entry", summary, input: { ...input, updates: "today's entry", was: existing.kind === "measurement" ? existing.value.toLocaleString() : "" }, entryId: existing.id };
    return reply(ctx, { tools: [call], text: `Updated today's ${MEASUREMENTS[m.name].label.toLowerCase()} from ${existing.kind === "measurement" ? existing.value.toLocaleString() : "—"} to ${m.value.toLocaleString()}${unit === "steps" ? "" : ` ${unit}`}.` }, [
      { type: "saveEntry", id: existing.id, entry: { ...entry, agent: BUILT_IN_AGENT } },
    ]);
  }
  const { call, action } = record(ctx, entry, summary, input);
  return reply(ctx, { tools: [call], text: `Recorded ${m.value.toLocaleString()} ${unit === "steps" ? "steps" : unit} for today.` }, [action]);
}

function recordReflection(ctx: Ctx): Reply {
  const { t } = ctx;
  const ratings: Partial<Record<"energy" | "mood" | "soreness" | "stress" | "sleepQuality", number>> = {};
  if (/very sore|really sore/.test(t)) ratings.soreness = 5;
  else if (/(a bit|slightly|little) sore/.test(t)) ratings.soreness = 3;
  else if (/sore/.test(t)) ratings.soreness = 4;
  if (/exhausted|drained/.test(t)) ratings.energy = 1;
  else if (/tired/.test(t)) ratings.energy = 2;
  else if (/energi[sz]ed|full of energy/.test(t)) ratings.energy = 4;
  if (/stressed/.test(t)) ratings.stress = 4;
  else if (/calm|relaxed/.test(t)) ratings.stress = 2;
  if (/\b(great|good|happy)\b/.test(t)) ratings.mood = 4;
  else if (/\b(low|down|sad|flat)\b/.test(t)) ratings.mood = 2;
  if (/slept (badly|poorly)|bad night/.test(t)) ratings.sleepQuality = 2;
  const note = describe(ctx.text.replace(/^(log a reflection:?)\s*/i, ""));
  const entry: EntryInput = { kind: "reflection", date: ctx.today, time: ctx.time, source: "agent", ratings, note };
  const rated = Object.entries(ratings).map(([k, v]) => `${k === "sleepQuality" ? "sleep quality" : k} ${v}`);
  const { call, action } = record(ctx, entry, `Reflection · ${rated.length ? rated.join(", ") : "note only"}`, { kind: "reflection", ...Object.fromEntries(Object.entries(ratings).map(([k, v]) => [k, String(v)])), note: "your words" });
  const tools: ToolCall[] = [call];
  let text = `Recorded as a reflection${rated.length ? `, rated from your words (${rated.join(", ")}). Change any rating with Edit.` : " with your note."}`;
  const strength = ctx.state.plans.find((p) => p.date === ctx.today && p.kind === "workout" && !p.outcome);
  if ((ratings.soreness ?? 0) >= 3 || (ratings.energy ?? 5) <= 2) {
    tools.push({
      tool: "read_plans",
      summary: "today's plans",
      input: { date: shortDate(ctx.today) },
      read: strength ? [`${strength.title} (unrecorded)`] : ["No workout planned today"],
    });
    if (strength) text += `\n\n${strength.title} is still planned for today. Going easier, or skipping it, is a normal choice; record whatever actually happens.`;
  }
  return reply(ctx, { tools, text }, [action]);
}

// ---- Goal values ----

const TITLE_FILLERS = new Set(["most", "least", "under", "over", "between", "than", "with", "from"]);

/** A number for a goal that reads goal values, when the request names the goal in at least two of its title's words. */
function goalValueIn(state: State, today: string, t: string): { goal: Goal; value: number } | undefined {
  const season = state.seasons.find((x) => x.id === state.currentSeasonId);
  for (const goal of season?.goals ?? []) {
    if (goal.reads.from !== "goalValues" || !appliesOn(goal, today)) continue;
    const words = goal.title.toLowerCase().split(/[^a-z]+/).filter((w) => w.length > 3 && !TITLE_FILLERS.has(w));
    if (words.filter((w) => t.includes(w)).length < Math.min(2, words.length) || words.length === 0) continue;
    const number = t.match(/\d+(?:\.\d+)?/);
    if (number) return { goal, value: Number(number[0]) };
  }
  return undefined;
}

function recordGoalValue(ctx: Ctx, { goal, value }: { goal: Goal; value: number }): Reply {
  const unit = goal.reads.from === "goalValues" ? goal.reads.unit : "";
  const earlier = goal.values.find((v) => v.on === ctx.today);
  const call: ToolCall = { tool: "record_goal_value", summary: `${value} ${unit} for “${goal.title}”`, input: { goal: goal.title, date: shortDate(ctx.today), value: `${value} ${unit}` }, goalId: goal.id, on: ctx.today };
  return reply(ctx, { tools: [call], text: earlier ? `Recorded. It replaces the ${earlier.value} ${unit} you had for today.` : "Recorded for today. The goal's status is worked out from it." }, [
    { type: "saveGoalValue", goalId: goal.id, value: { on: ctx.today, value, source: "agent", agent: BUILT_IN_AGENT } },
  ]);
}

// ---- Offers ----

/** The newest open offer, when the person says "yes" in words instead of on the card. */
function confirm(ctx: Ctx): Reply {
  const open = ctx.state.offers.some((o) => o.status === "open");
  if (!open) return say(ctx, "There's nothing waiting for your yes right now.");
  return say(ctx, "I don't apply changes myself, even when you tell me to: the yes is yours, on the offer's card above, so you always see exactly what changes first.");
}

function programRequest(ctx: Ctx, request: "travel" | "rdl"): Reply {
  const { state, today } = ctx;
  const program = state.programs.find((pr) => state.plans.some((p) => p.programId === pr.id && p.date > today && !p.outcome));
  const nextMon = addDays(weekStart(today), 7);
  const reads: ToolCall[] = [];
  if (request === "travel") {
    const next = state.plans.filter((p) => p.date >= nextMon && p.date < addDays(nextMon, 7)).sort((a, b) => a.date.localeCompare(b.date));
    reads.push({
      tool: "read_plans",
      summary: `next week, ${shortDate(nextMon)} – ${shortDate(addDays(nextMon, 6))}`,
      input: { from: shortDate(nextMon), to: shortDate(addDays(nextMon, 6)) },
      read: next.length ? next.map((p) => `${shortDate(p.date)}: ${p.title}${p.programWeek ? ` (${state.programs.find((x) => x.id === p.programId)?.name}, week ${p.programWeek})` : ""}`) : ["Nothing planned"],
    });
  } else {
    const deadlifts = state.plans.filter((p) => p.programId === program?.id && p.date > today && !p.outcome && p.work?.kind === "strength" && p.work.exercises.some((x) => x.exerciseId === "ex-deadlift"));
    reads.push({
      tool: "read_plans",
      summary: `${program?.name ?? "programs"}, upcoming workouts with deadlifts`,
      input: { program: program?.name ?? "—", exercise: "Deadlift" },
      read: deadlifts.length ? [`${deadlifts.length} unrecorded workouts with deadlifts, ${shortDate(deadlifts[0].date)} – ${shortDate(deadlifts[deadlifts.length - 1].date)}`] : ["No upcoming deadlifts"],
    });
    reads.push({ tool: "read_log", summary: "deadlifts you've recorded", input: { exercise: "Deadlift" }, read: [`Strength B: 3 × 5 at 205 lb, effort 7–9`] });
  }
  const offered = program ? requestedOffer(state, program.id, request, today) : null;
  if (!offered) return reply(ctx, { tools: reads, text: "Nothing in your plans needs to change for that." });
  const { call, action } = offerCall(offered, { program: program?.name ?? "", writes: offered.count });
  const text =
    request === "travel"
      ? `I'd clear Monday to Friday and set those days aside, so your day habits aren't judged while you're away. ${program?.name} carries on with the following week when you're back.`
      : "Romanian deadlifts train the same hinge with less load on the lower back. I've started below your deadlift working weight, so the first sessions should feel easy.";
  return reply(ctx, { tools: [...reads, call], text }, [action]);
}

/**
 * Progression is the agent's job. It reads what was recorded and the person's
 * progression rules, follows the most specific rule that fits (exercise, then
 * system, then activity type), names it, and offers the next workout's targets.
 */
function nextLoad(state: State, today: string, exerciseId: string) {
  const exercise = state.exercises.find((x) => x.id === exerciseId);
  const name = exercise?.name ?? "that lift";
  const next = state.plans
    .filter((p) => p.date >= today && !p.outcome && p.work?.kind === "strength" && p.work.exercises.some((x) => x.exerciseId === exerciseId))
    .sort((a, b) => a.date.localeCompare(b.date))[0];
  const last = state.entries
    .filter((e): e is Extract<Entry, { kind: "training" }> => e.kind === "training" && e.exercises.some((x) => x.exerciseId === exerciseId))
    .sort((a, b) => b.date.localeCompare(a.date))[0];
  const lastSets = last?.exercises.find((x) => x.exerciseId === exerciseId)?.sets.filter((x) => x.type === "working") ?? [];
  const work = next?.work?.kind === "strength" ? next.work : undefined;
  const target = work?.exercises.find((x) => x.exerciseId === exerciseId);
  // The system that strength work belongs to this season, when it carries a rule.
  const system = allHabits(state, state.currentSeasonId, today).find(
    (x) => x.system.progression && x.habit.measure.kind !== "checkin" && x.habit.measure.matcher.type === "training" && x.habit.measure.matcher.activity === "strength",
  )?.system;
  const activityRule = state.progressionRules.find((r) => r.activity === "strength");
  const rule = target?.progression
    ? { where: `your rule on ${name} in ${next?.title}`, text: target.progression }
    : system?.progression
      ? { where: `your rule on “${system.title}”`, text: system.progression }
      : activityRule
        ? { where: "your rule for strength", text: activityRule.text }
        : undefined;
  const tools: ToolCall[] = [
    {
      tool: "read_log",
      summary: `your last ${name}`,
      input: { exercise: name, latest: "1" },
      read: last ? [`${last.name}, ${shortDate(last.date)}: ${lastSets.map((x) => `${x.reps ?? "?"} at ${x.load ?? "?"} lb`).join(", ")}`] : [`No ${name} recorded`],
    },
    { tool: "read_plans", summary: `next workout with ${name}`, input: { exercise: name }, read: next ? [`${next.title} on ${shortDate(next.date)}`] : ["None planned"] },
    { tool: "read_season", summary: "progression rules", input: { activity: "strength" }, read: rule ? [`${rule.where}: “${rule.text}”`] : ["No progression rules"] },
  ];
  const base = { name, tools, last, next, rule };
  if (!next || !work || !target || !last || lastSets.length === 0) return { ...base, result: "missing" as const };
  if (!rule) return { ...base, result: "noRule" as const };
  const working = target.sets.filter((x) => x.type === "working");
  const repsHit = lastSets.every((x, i) => {
    const want = working[i]?.reps ?? working[0]?.reps;
    const need = !want ? 1 : want.kind === "exact" ? want.reps : want.kind === "range" ? want.min : 1;
    return x.reps !== undefined && x.reps >= need;
  });
  const lastLoad = Math.max(...lastSets.map((x) => x.load ?? 0));
  if (!repsHit) return { ...base, lastLoad, result: "repeat" as const };
  const step = /upper/.test(rule.text) && ["ex-bench", "ex-ohp"].includes(exerciseId) ? 2.5 : 5;
  const load = lastLoad + step;
  const after = { work: { ...work, exercises: work.exercises.map((x) => (x.exerciseId === exerciseId ? { ...x, sets: x.sets.map((st) => (st.type === "working" ? { ...st, load: { kind: "absolute" as const, value: load } } : st)) } : x)) } };
  const write: Write = { op: "revise", planId: next.id, after, line: `${next.title} on ${shortDate(next.date)}: ${name.toLowerCase()} working sets at ${load} lb, up from ${lastLoad} lb last time` };
  return { ...base, lastLoad, load, result: "offer" as const, offered: draftOffer(state, `${name} at ${load} lb`, [write]) };
}

function progressionRequest(ctx: Ctx): Reply {
  const exerciseId = /deadlift/.test(ctx.t) ? "ex-deadlift" : /bench/.test(ctx.t) ? "ex-bench" : "ex-squat";
  const p = nextLoad(ctx.state, ctx.today, exerciseId);
  if (p.result === "missing") return reply(ctx, { tools: p.tools, text: `I need a recorded ${p.name} session and an upcoming workout with it before I can suggest the next load.` });
  if (p.result === "noRule") return reply(ctx, { tools: p.tools, text: `You haven't written a progression rule for ${p.name} yet. Add one to the exercise, the system, or strength in You, and I'll follow it.` });
  if (p.result === "repeat") return reply(ctx, { tools: p.tools, text: `Not every working set of ${p.name} hit its reps last time, so following ${p.rule?.where} I'd repeat ${p.lastLoad} lb on ${shortDate(p.next?.date ?? ctx.today)}. Nothing to change.` });
  const { call, action } = offerCall(p.offered, { rule: p.rule?.where ?? "", writes: "1 revised workout" });
  return reply(ctx, { tools: [...p.tools, call], text: `Every working set of ${p.name} hit its reps at ${p.lastLoad} lb, so I'd go to ${p.load} lb on ${shortDate(p.next?.date ?? ctx.today)}, following ${p.rule?.where}: “${p.rule?.text}”` }, [action]);
}

/**
 * After a strength session is recorded, the agent suggests the next targets for
 * the first of its exercises a rule moves on. A suggestion nobody asked for
 * starts its own turn. None follows a session recorded on an off day, none when
 * nothing is worth saying, and none in Read only.
 */
export function suggestAfterSession(state: State, today: string, dispatch: Dispatch, entryId: string) {
  const entry = state.entries.find((e) => e.id === entryId);
  if (entry?.kind !== "training" || entry.activity !== "strength" || isOffDay(state, entry.date) || state.agentMode === "readOnly") return;
  for (const recorded of entry.exercises) {
    const p = nextLoad(state, today, recorded.exerciseId);
    if (p.result !== "offer" || p.last?.id !== entryId) continue;
    const { call, action } = offerCall(p.offered, { rule: p.rule?.where ?? "", writes: "1 revised workout" });
    dispatch(action);
    const text = `Every working set of ${p.name.toLowerCase()} hit its reps at ${p.lastLoad} lb in ${entry.name}. Following ${p.rule?.where}, “${p.rule?.text}”, I'd go to ${p.load} lb next time.`;
    dispatch({ type: "addTurns", turns: [{ id: uid("t"), date: today, time: nowTime(), from: "agent", unprompted: true, tools: [...p.tools, call], text }] });
    return;
  }
}

/** The calorie habit that applies today; an ended one is history, not something to read or change. */
function calorieHabit(state: State, today: string) {
  return allHabits(state, state.currentSeasonId, today).find((x) => x.habit.measure.kind === "amount" && x.habit.measure.matcher.type === "calories")?.habit;
}

function calorieReads(ctx: Ctx): { tools: ToolCall[]; calc: ReturnType<typeof estimateCalories> } {
  const { state, today } = ctx;
  const p = state.profile;
  const calc = estimateCalories(p, state, today);
  const habit = calorieHabit(state, today);
  const change = habit ? targetChangeOn(habit, today) : undefined;
  const tools: ToolCall[] = [
    {
      tool: "read_season",
      summary: habit ? `“${habit.title}”` : "calorie habits",
      input: { habit: habit?.title ?? "calories" },
      read: habit ? [`${targetPhrase(change, "kcal")} a day, since ${change ? shortDate(change.from) : "—"}`] : ["No calorie habit this season"],
    },
    {
      tool: "read_profile",
      summary: "age, sex, height, activity level, aim",
      input: {},
      read: calc
        ? [`${calc.age}, ${p.sex}, ${Math.floor(p.heightIn / 12)}′${p.heightIn % 12}″`, calc.factorLabel, `Aim: ${p.calorieAdjustment > 0 ? "+" : ""}${p.calorieAdjustment} kcal a day`]
        : ["Profile"],
    },
    { tool: "read_log", summary: "latest body weight", input: { measurement: "weight", latest: "1" }, read: calc ? [`${calc.weightLb} lb on ${shortDate(calc.weightDate)}`] : ["No weight recorded"] },
  ];
  return { tools, calc };
}

function openTargetOffer(state: State, habitId: string): Offer | undefined {
  return state.offers.find((x) => x.status === "open" && x.writes.some((w) => w.op === "setTarget" && w.habitId === habitId));
}

function explainCalories(ctx: Ctx): Reply {
  const { state, today } = ctx;
  const { tools, calc } = calorieReads(ctx);
  const habit = calorieHabit(state, today);
  if (!habit) return reply(ctx, { tools, text: "You don't have a calorie habit this season, so there's no calorie target. Add one to a system if you'd like one." });
  const change = targetChangeOn(habit, today);
  const lines = [`Your target is ${targetPhrase(change, "kcal")} a day, since ${change ? shortDate(change.from) : "the start of the season"}. Targets only change when you change them.`];
  if (!calc) return reply(ctx, { tools, text: `${lines[0]}\n\nRecord your body weight and I can show the math for a suggested target.` });
  lines.push(
    [
      "Here's the math from your profile today:",
      `• Resting burn (Mifflin–St Jeor): ${calc.bmr.toLocaleString()} kcal, from ${calc.weightLb} lb, your height, age ${calc.age} and sex`,
      `• × ${calc.factor} for ${calc.factorLabel.toLowerCase()}: ${calc.maintenance.toLocaleString()} kcal to maintain`,
      `• ${calc.adjustment < 0 ? "−" : "+"} ${Math.abs(calc.adjustment)} for your aim, rounded: ${calc.suggested.toLocaleString()} kcal`,
    ].join("\n"),
  );
  lines.push("Training isn't added back: your activity level already covers it.");
  if (calc.suggested !== change?.value) {
    lines.push(
      openTargetOffer(state, habit.id)
        ? `The math gives ${calc.suggested.toLocaleString()} now, and there's an open offer to change the target, earlier in our conversation.`
        : `The math gives ${calc.suggested.toLocaleString()} now. Say “suggest a new calorie target” and I'll offer the change.`,
    );
  }
  return reply(ctx, { tools, text: lines.join("\n\n") });
}

function suggestCalorieTarget(ctx: Ctx): Reply {
  const { state, today } = ctx;
  const { tools, calc } = calorieReads(ctx);
  const habit = calorieHabit(state, today);
  if (!habit || !calc) return reply(ctx, { tools, text: "I need a calorie habit and a body weight before I can suggest a target." });
  const current = targetChangeOn(habit, today);
  if (calc.suggested === current?.value) return reply(ctx, { tools, text: `Your target already matches the math: ${calc.suggested.toLocaleString()} kcal.` });
  if (openTargetOffer(state, habit.id)) return reply(ctx, { tools, text: "There's already an open offer for that target, earlier in our conversation. Say yes or not now there first." });
  const write: Write = { op: "setTarget", habitId: habit.id, value: calc.suggested, line: `${habit.title}: about ${calc.suggested.toLocaleString()} kcal a day from today${current?.value ? `, instead of ${current.value.toLocaleString()}` : ""}` };
  const { call, action } = offerCall(draftOffer(state, "Set the calorie target", [write]), { habit: habit.title, value: `${calc.suggested} kcal` });
  return reply(ctx, { tools: [...tools, call], text: `From your profile and latest weight: ${calc.maintenance.toLocaleString()} kcal to maintain, ${calc.adjustment} for your aim. Earlier days keep the target they had.` }, [action]);
}

/** A record_entry card's line, from the entry as it is now. */
export function recordedSummary(state: State, call: Extract<ToolCall, { tool: "record_entry" }>): { entry?: Entry; title: string } {
  const entry = state.entries.find((e) => e.id === call.entryId);
  return { entry, title: entry ? entryTitle(entry) : call.summary };
}
