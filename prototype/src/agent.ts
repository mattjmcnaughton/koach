// The simulated agent: deterministic keyword matching in the browser, standing
// in for Koach's own agent or one the person connects. It works only through the
// tools below, which mirror what the API and MCP server will offer. It records
// what the person asks it to record; everything else it drafts as a proposal.
import {
  type Activity,
  type AgentTool,
  type Entry,
  type PlanItem,
  type Proposal,
  type State,
  type ToolCall,
  type Turn,
  MEASUREMENTS,
  OUTCOME_LABELS,
  activityLabel,
  addDays,
  entryTitle,
  shortDate,
  uid,
} from "./domain";
import { type AgentReply, mealNutrition, mentionsFood, recognizeUsualMeal, simulateAgent } from "./food";
import { allPractices, estimateCalories, formatAmount, targetChangeOn, targetPhrase } from "./practices";
import { draftRequest, liveEdits } from "./proposals";
import type { Action, EntryInput } from "./state";

export const AGENT_TOOLS: { id: AgentTool; label: string; description: string }[] = [
  { id: "read_log", label: "Read the log", description: "Entries over a span of dates: training, meals, drinks, measurements, reflections and moments." },
  { id: "read_plans", label: "Read plans", description: "Plan items, programs and their outcomes." },
  { id: "read_season", label: "Read the season", description: "Goals, practices and their targets." },
  { id: "read_profile", label: "Read the profile", description: "The steady facts calorie math needs." },
  { id: "read_weather", label: "Read the weather", description: "The forecast for your home location, for plans that depend on it." },
  { id: "record_entry", label: "Record an entry", description: "Any kind of entry, but only what you ask it to record. It takes effect at once with the agent as source; edit or undo it any time." },
  { id: "ask_clarifying_question", label: "Ask a clarifying question", description: "Only when the answer would materially change an estimate." },
  { id: "draft_proposal", label: "Draft a proposal", description: "Any change to plans, programs or targets, and anything it starts on its own. Nothing changes until you apply it." },
];

/** Tappable requests that make the demo easy to drive. */
export function starters(state: State, today: string): string[] {
  const calories = caloriePractice(state);
  const target = calories ? targetChangeOn(calories, today)?.value : undefined;
  return [
    "Chicken burrito bowl, extra rice",
    "Rode 45 minutes, 12 miles",
    "Weighed 171.8 this morning",
    "8,400 steps today",
    "Coffee with Jo",
    "Feeling tired and a bit sore today",
    "What should I squat next?",
    "I'm travelling next week",
    "Swap deadlifts for Romanian deadlifts",
    target ? `Why is my calorie target ${target.toLocaleString()}?` : "Why is my calorie target what it is?",
  ];
}

export function turnForProposal(state: State, proposalId: string): Turn | undefined {
  return state.conversation.find((t) => t.tools?.some((c) => c.tool === "draft_proposal" && c.proposalId === proposalId));
}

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

function run(dispatch: Dispatch, person: Turn, reply: Reply) {
  for (const a of reply.actions) dispatch(a);
  dispatch({ type: "addTurns", turns: [person, reply.turn] });
}

export function converse(state: State, today: string, dispatch: Dispatch, text: string) {
  const person: Turn = { id: uid("t"), date: today, time: nowTime(), from: "you", text };
  run(dispatch, person, respond(state, today, text));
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
  run(dispatch, person, { ...r, turn: { ...r.turn, text: r.turn.text ? `${lead}\n\n${r.turn.text}` : lead } });
}

/** The person taps an option on a clarifying question; the agent carries on with the original request. */
export function answerQuestion(state: State, today: string, dispatch: Dispatch, turnId: string, call: Extract<ToolCall, { tool: "ask_clarifying_question" }>, index: number) {
  const option = call.options[index];
  dispatch({ type: "answerQuestion", turnId, key: call.key, answer: option.label });
  const person: Turn = { id: uid("t"), date: today, time: nowTime(), from: "you", text: option.label };
  run(dispatch, person, respond(state, today, call.about, { ...call.answers, [call.key]: option.value }));
}

interface Reply {
  turn: Turn;
  actions: Action[];
}

/** The agent's reply to a request, and what it does (recording or drafting) as actions. */
export function respond(state: State, today: string, text: string, answers: Record<string, number> = {}): Reply {
  const t = text.toLowerCase().trim();
  const ctx: Ctx = { state, today, text, t, answers, time: nowTime() };
  if (/calorie/.test(t) && /\b(suggest|update|change|lower|raise|new|adjust)\b/.test(t)) return suggestCalorieTarget(ctx);
  if (/calorie/.test(t)) return explainCalories(ctx);
  if (/\b(travel|travelling|traveling|away|trip|holiday|vacation)\b/.test(t)) return programRequest(ctx, "travel");
  if (/\b(swap|replace|instead)\b/.test(t)) return /deadlift/.test(t) ? programRequest(ctx, "rdl") : say(ctx, "In this prototype I can only swap deadlifts for Romanian deadlifts. Ask for that and I'll draft it.");
  if (/^(yes|yep|yeah|ok|okay|sure|do it|go ahead|apply|please do|sounds good)\b/.test(t)) return confirm(ctx);
  if (/\b(progress|progression|next weights?|squat next|lift next|next squat)\b/.test(t)) return progressionRequest(ctx);
  const measured = measurementIn(t);
  if (measured) return recordMeasurement(ctx, measured);
  if (/\bwater\b/.test(t)) return recordWater(ctx);
  const moment = momentIn(ctx.text);
  if (moment && !mentionsFood(t)) return recordMoment(ctx, moment);
  if (/\b(feel|feeling|felt|reflection)\b/.test(t)) return recordReflection(ctx);
  const drink = DRINKS.find((d) => d.words.some((w) => new RegExp(`\\b${w}`).test(t)));
  if (drink && !mentionsFood(t)) return recordDrink(ctx, drink);
  if (TRAINING.some((x) => x.re.test(t))) return recordTraining(ctx);
  if (/\b(sore|tired|stressed|exhausted|drained)\b/.test(t)) return recordReflection(ctx);
  if (mentionsFood(t) || recognizeUsualMeal(t, state.usualMeals) || /\b(ate|eat|breakfast|lunch|dinner|snack|meal)\b/.test(t)) return recordMeal(ctx);
  return say(
    ctx,
    "I can't do that in this prototype yet. I can record a meal (or a photo of one), a drink, training, steps, weight, sleep, time with someone or how you feel; suggest your next loads from your progression rules; draft program changes, such as clearing a week for travel or swapping an exercise; and explain your calorie target.",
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
  return { call: { tool: "record_entry", summary, input, entryId: id }, action: { type: "saveEntry", id, entry: { ...entry, agent: AGENT_NAME } } };
}

/** Koach's own agent. A connected agent, such as Claude through the MCP server, records under its own name. */
const AGENT_NAME = "Koach";

function ask(ctx: Ctx, key: string, question: string, options: { label: string; value: number }[]): Reply {
  return reply(ctx, { tools: [{ tool: "ask_clarifying_question", key, question, options, about: ctx.text, answers: ctx.answers }] });
}

function propose(proposal: Proposal, input: Record<string, string>): { call: ToolCall; action: Action } {
  return { call: { tool: "draft_proposal", proposalId: proposal.id, input }, action: { type: "addProposal", proposal } };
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

const WATER_OPTIONS = [
  { label: "A glass (250 ml)", value: 250 },
  { label: "A bottle (500 ml)", value: 500 },
  { label: "A big bottle (750 ml)", value: 750 },
];

function waterMl(t: string): number | undefined {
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

function recordWater(ctx: Ctx): Reply {
  const ml = waterMl(ctx.t) ?? ctx.answers.water;
  // The amount is what a water practice sums, so it's worth asking.
  if (ml === undefined) return ask(ctx, "water", "About how much water?", WATER_OPTIONS);
  const entry: EntryInput = { kind: "drink", date: ctx.today, time: ctx.time, source: "agent", what: "Water", volumeMl: ml };
  const { call, action } = record(ctx, entry, `Drink · Water · ${ml.toLocaleString()} ml`, { kind: "drink", what: "Water", volume: `${ml} ml` });
  const drunk = ctx.state.entries.filter((e) => e.date === ctx.today && e.kind === "drink" && e.what === "Water").reduce((sum, e) => sum + (e.kind === "drink" ? (e.volumeMl ?? 0) : 0), 0) + ml;
  return reply(ctx, { tools: [call], text: `Recorded ${ml.toLocaleString()} ml of water. That's ${formatAmount(drunk / 1000, "L")} today.` }, [action]);
}

const DRINKS: { words: string[]; what: string; ml: number; kcal: number }[] = [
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
  const given = waterMl(ctx.t);
  const ml = given ?? d.ml;
  const kcal = Math.round((d.kcal * ml) / d.ml);
  const entry: EntryInput = {
    kind: "drink",
    date: ctx.today,
    time: ctx.time,
    source: "agent",
    what: d.what,
    volumeMl: ml,
    calories: kcal,
    estimates: given === undefined ? ["volumeMl", "calories"] : ["calories"],
  };
  const { call, action } = record(ctx, entry, `Drink · ${d.what} · ≈ ${kcal} kcal`, { kind: "drink", what: d.what, volume: `${given === undefined ? "≈ " : ""}${ml} ml` });
  return reply(ctx, { tools: [call], text: `Recorded. The calories${given === undefined ? " and amount" : ""} are my estimate (≈); only plain water counts toward your water practice.` }, [action]);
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
  // Training on a day with planned rest: offered as a suggestion, never assumed.
  const rest = todays.find((p) => p.kind === "rest" && !p.outcome);
  const entry: EntryInput = { kind: "training", date: today, time: ctx.time, source: "agent", agent: AGENT_NAME, name: planned?.title ?? activityLabel(activity), activity, durationMin, distanceMi, exercises: [] };
  const id = uid("e");
  const detail = [durationMin && `${durationMin} min`, distanceMi && `${distanceMi} mi`].filter(Boolean).join(", ");
  const input: Record<string, string> = { kind: "training", activity: activityLabel(activity) };
  if (durationMin) input.duration = `${durationMin} min`;
  if (distanceMi) input.distance = `${distanceMi} mi`;
  if (planned) input.fulfils = `${planned.title} (today's plan)`;
  const call: ToolCall = { tool: "record_entry", summary: `Training · ${entry.name}${detail ? ` · ${detail}` : ""}`, input, entryId: id, planId: planned?.id };
  // What the person did is what they asked to record; it fulfils today's matching plan.
  const action: Action = planned ? { type: "recordOutcome", planId: planned.id, kind: "done", entry, entryId: id } : { type: "saveEntry", id, entry };
  if (rest && !planned) {
    const proposal: Proposal = {
      id: uid("prop"),
      title: "Planned rest: mark as replaced",
      rationale: `You had rest planned today, and ${entry.name.toLowerCase()} happened instead.`,
      origin: "suggestion",
      status: "open",
      agent: AGENT_NAME,
      edits: [{ op: "setOutcome", planId: rest.id, kind: "replaced", entryId: id, why: `Linked to ${entry.name}, which happened instead.` }],
    };
    const drafted = propose(proposal, { origin: "suggestion", plan: `Rest day, ${shortDate(today)}`, outcome: "replaced" });
    return reply(
      ctx,
      { tools: [read, call, drafted.call], text: "Recorded. You had rest planned today, so I've suggested marking it replaced by this session. Nothing changes unless you apply it." },
      [action, drafted.action],
    );
  }
  const text = planned
    ? `Recorded, and marked today's ${planned.title} done. Undo puts the plan back to not recorded.${activity === "strength" ? " Add your sets with Edit when you have a moment." : ""}`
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
    const { id, ...before } = existing;
    const call: ToolCall = { tool: "record_entry", summary, input: { ...input, updates: "today's entry" }, entryId: id, replaced: before as EntryInput as Entry };
    return reply(ctx, { tools: [call], text: `Updated today's ${MEASUREMENTS[m.name].label.toLowerCase()} to ${m.value.toLocaleString()}${unit === "steps" ? "" : ` ${unit}`}. Undo puts back ${existing.kind === "measurement" ? existing.value.toLocaleString() : ""}.` }, [
      { type: "saveEntry", id, entry: { ...entry, agent: AGENT_NAME } },
    ]);
  }
  const { call, action } = record(ctx, entry, summary, input);
  return reply(ctx, { tools: [call], text: `Recorded ${m.value.toLocaleString()} ${unit === "steps" ? "steps" : unit} for today.` }, [action]);
}

/** "Coffee with Jo" or "a call with Sam": time with someone, tagged friends. Meditation gets its own tag. */
function momentIn(text: string): { name: string; tags: string[]; durationMin?: number } | undefined {
  const min = text.match(/(\d+)\s*(min|mins|minutes)\b/i);
  const durationMin = min ? Number(min[1]) : undefined;
  if (/meditat/i.test(text)) return { name: "Meditation", tags: ["meditation"], durationMin };
  const withSomeone = text.match(/^(?:had\s+|went for\s+)?(?:a\s+)?([a-z ]{2,24}?)\s+with\s+([A-Z][a-z]+)/i);
  if (withSomeone) {
    const what = withSomeone[1].trim();
    return { name: `${what.charAt(0).toUpperCase()}${what.slice(1)} with ${withSomeone[2]}`, tags: ["friends"], durationMin };
  }
  return undefined;
}

function recordMoment(ctx: Ctx, m: { name: string; tags: string[]; durationMin?: number }): Reply {
  const entry: EntryInput = { kind: "moment", date: ctx.today, time: ctx.time, source: "agent", name: m.name, tags: m.tags, durationMin: m.durationMin };
  const { call, action } = record(ctx, entry, `Moment · ${m.name} · ${m.tags.map((x) => `#${x}`).join(" ")}`, { kind: "moment", tags: m.tags.join(", ") });
  const counts = m.tags.includes("friends") ? " It counts toward seeing a friend." : "";
  return reply(ctx, { tools: [call], text: `Recorded as a moment.${counts}` }, [action]);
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

// ---- Proposals ----

function confirm(ctx: Ctx): Reply {
  const open = [...ctx.state.conversation]
    .reverse()
    .flatMap((t) => [t.showProposalId, ...(t.tools ?? []).map((c) => (c.tool === "draft_proposal" ? c.proposalId : undefined))])
    .map((id) => ctx.state.proposals.find((p) => p.id === id))
    .find((p) => p?.status === "open");
  if (!open) return say(ctx, "There's nothing waiting for you to apply right now.");
  return reply(ctx, {
    text: "I don't apply changes myself, even when you tell me to: you do, so you always see exactly what changes first. Here it is again; tap Apply when you're ready.",
    showProposalId: open.id,
  });
}

function programRequest(ctx: Ctx, request: "travel" | "rdl"): Reply {
  const { state, today } = ctx;
  const program = state.programs.find((pr) => state.plans.some((p) => p.programId === pr.id && p.date > today && !p.outcome));
  const nextMon = addDays(today, 7 - ((new Date(`${today}T12:00`).getDay() + 6) % 7));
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
  const proposal = program ? draftRequest(state, program.id, request, today) : null;
  if (!proposal) return reply(ctx, { tools: reads, text: "Nothing in your plans needs to change for that." });
  const { call, action } = propose(proposal, { origin: "requested", program: program?.name ?? "", edits: `${proposal.edits.length} ${request === "travel" ? "removed" : "revised"} workouts` });
  const text =
    request === "travel"
      ? `Here's what I'd change. ${program?.name} carries on as before when you're back. Review it or see it in the week; nothing changes until you apply it.`
      : `I've started below your deadlift working weight, so the first sessions should feel easy. Review the ${proposal.edits.length} workouts; nothing changes until you apply it.`;
  return reply(ctx, { tools: [...reads, call], text }, [action]);
}

/**
 * The agent handles progression: it reads what was recorded and the person's
 * progression rules, using the most specific rule that fits (exercise, then
 * goal, then activity type), and drafts the next targets as a proposal.
 */
function progressionRequest(ctx: Ctx): Reply {
  const { state, today } = ctx;
  const exerciseId = /deadlift/.test(ctx.t) ? "ex-deadlift" : /bench/.test(ctx.t) ? "ex-bench" : "ex-squat";
  const exercise = state.exercises.find((x) => x.id === exerciseId);
  const name = exercise?.name ?? "that lift";
  const next = state.plans
    .filter((p) => p.date >= today && !p.outcome && p.work?.kind === "strength" && p.work.exercises.some((x) => x.exerciseId === exerciseId))
    .sort((a, b) => a.date.localeCompare(b.date))[0];
  const last = state.entries
    .filter((e): e is Extract<Entry, { kind: "training" }> => e.kind === "training" && e.exercises.some((x) => x.exerciseId === exerciseId))
    .sort((a, b) => b.date.localeCompare(a.date))[0];
  const lastSets = last?.exercises.find((x) => x.exerciseId === exerciseId)?.sets.filter((x) => x.type === "working") ?? [];
  const target = next?.work?.kind === "strength" ? next.work.exercises.find((x) => x.exerciseId === exerciseId) : undefined;
  const goal = state.seasons
    .find((x) => x.id === state.currentSeasonId)
    ?.goals.find((g) => g.progression && g.practices.some((p) => p.measure.kind !== "checkin" && p.measure.matcher.type === "training" && p.measure.matcher.activity === "strength"));
  const activityRule = state.progressionRules.find((r) => r.activity === "strength");
  const rule = target?.progression
    ? { where: `your rule on ${name} in ${next?.title}`, text: target.progression }
    : goal?.progression
      ? { where: `your rule on “${goal.title}”`, text: goal.progression }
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
  if (!next || !target || !last || lastSets.length === 0) return reply(ctx, { tools, text: `I need a recorded ${name} session and an upcoming workout with it before I can suggest the next load.` });
  if (!rule) return reply(ctx, { tools, text: `You haven't written a progression rule for ${name} yet. Add one to the exercise, the goal, or strength in You, and I'll follow it.` });
  const working = target.sets.filter((x) => x.type === "working");
  const repsHit = lastSets.every((x, i) => {
    const want = working[i]?.reps ?? working[0]?.reps;
    const need = !want ? 1 : want.kind === "exact" ? want.reps : want.kind === "range" ? want.min : 1;
    return x.reps !== undefined && x.reps >= need;
  });
  const lastLoad = Math.max(...lastSets.map((x) => x.load ?? 0));
  if (!repsHit) return reply(ctx, { tools, text: `Not every working set of ${name} hit its reps last time, so following ${rule.where} I'd repeat ${lastLoad} lb on ${shortDate(next.date)}. Nothing to change.` });
  const step = /upper/.test(rule.text) && ["ex-bench", "ex-ohp"].includes(exerciseId) ? 2.5 : 5;
  const load = lastLoad + step;
  const work = next.work?.kind === "strength" ? next.work : undefined;
  if (!work) return say(ctx, "Nothing to change.");
  const proposal: Proposal = {
    id: uid("prop"),
    title: `${name} at ${load} lb on ${shortDate(next.date)}`,
    rationale: `Every working set hit its reps at ${lastLoad} lb last time. Following ${rule.where}: “${rule.text}”`,
    origin: "requested",
    status: "open",
    agent: AGENT_NAME,
    edits: [
      {
        op: "revise",
        planId: next.id,
        after: {
          work: {
            ...work,
            exercises: work.exercises.map((x) =>
              x.exerciseId === exerciseId ? { ...x, sets: x.sets.map((st) => (st.type === "working" ? { ...st, load: { kind: "absolute" as const, value: load } } : st)) } : x,
            ),
          },
        },
        why: `${name} working sets at ${load} lb instead of ${lastLoad} lb.`,
      },
    ],
  };
  const { call, action } = propose(proposal, { origin: "requested", rule: rule.where, edits: "1 revised workout" });
  return reply(
    ctx,
    { tools: [...tools, call], text: `Every working set of ${name} hit its reps at ${lastLoad} lb, so I'd go to ${load} lb on ${shortDate(next.date)}, following ${rule.where}. Nothing changes until you apply it.` },
    [action],
  );
}

function caloriePractice(state: State) {
  return allPractices(state, state.currentSeasonId).find((x) => x.practice.measure.kind === "amount" && x.practice.measure.matcher.type === "calories")?.practice;
}

function calorieReads(ctx: Ctx): { tools: ToolCall[]; calc: ReturnType<typeof estimateCalories> } {
  const { state, today } = ctx;
  const p = state.profile;
  const calc = estimateCalories(p, state, today);
  const practice = caloriePractice(state);
  const change = practice ? targetChangeOn(practice, today) : undefined;
  const tools: ToolCall[] = [
    {
      tool: "read_season",
      summary: practice ? `“${practice.title}”` : "calorie practices",
      input: { practice: practice?.title ?? "calories" },
      read: practice ? [`${targetPhrase(change, "kcal")} a day, since ${change ? shortDate(change.from) : "—"}`] : ["No calorie practice this season"],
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

function openTargetProposal(state: State, practiceId: string): Proposal | undefined {
  return state.proposals.find((x) => x.status === "open" && liveEdits(state, x).some((e) => e.op === "setTarget" && e.practiceId === practiceId));
}

function explainCalories(ctx: Ctx): Reply {
  const { state, today } = ctx;
  const { tools, calc } = calorieReads(ctx);
  const practice = caloriePractice(state);
  if (!practice) return reply(ctx, { tools, text: "You don't have a calorie practice this season, so there's no calorie target. Add one to a goal if you'd like one." });
  const change = targetChangeOn(practice, today);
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
    const existing = openTargetProposal(state, practice.id);
    lines.push(
      existing
        ? `The math gives ${calc.suggested.toLocaleString()} now, so there's an open suggestion to change it. It's below.`
        : `The math gives ${calc.suggested.toLocaleString()} now. Say “suggest a new calorie target” and I'll draft the change for you to apply.`,
    );
    if (existing) return reply(ctx, { tools, text: lines.join("\n\n"), showProposalId: existing.id });
  }
  return reply(ctx, { tools, text: lines.join("\n\n") });
}

function suggestCalorieTarget(ctx: Ctx): Reply {
  const { state, today } = ctx;
  const { tools, calc } = calorieReads(ctx);
  const practice = caloriePractice(state);
  if (!practice || !calc) return reply(ctx, { tools, text: "I need a calorie practice and a body weight before I can suggest a target." });
  const current = targetChangeOn(practice, today);
  if (calc.suggested === current?.value) return reply(ctx, { tools, text: `Your target already matches the math: ${calc.suggested.toLocaleString()} kcal.` });
  const existing = openTargetProposal(state, practice.id);
  if (existing) return reply(ctx, { tools, text: "There's already an open proposal for that. Adjust the number before applying if you like.", showProposalId: existing.id });
  const proposal: Proposal = {
    id: uid("prop"),
    title: `Set the calorie target to about ${calc.suggested.toLocaleString()} kcal`,
    rationale: `From your profile and latest weight: ${calc.maintenance.toLocaleString()} kcal to maintain, ${calc.adjustment} for your aim.`,
    origin: "requested",
    status: "open",
    edits: [{ op: "setTarget", practiceId: practice.id, value: calc.suggested, why: "Applies from today; earlier days keep the target they had." }],
  };
  const { call, action } = propose(proposal, { origin: "requested", practice: practice.title, value: `${calc.suggested} kcal` });
  return reply(ctx, { tools: [...tools, call], text: "Here's the change. Your target stays as it is until you apply it, and you can adjust the number first." }, [action]);
}

/** A record_entry card's line, from the entry as it is now. */
export function recordedSummary(state: State, call: Extract<ToolCall, { tool: "record_entry" }>): { entry?: Entry; title: string } {
  const entry = state.entries.find((e) => e.id === call.entryId);
  return { entry, title: entry ? entryTitle(entry) : call.summary };
}
