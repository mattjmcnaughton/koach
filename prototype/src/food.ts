// Meals, portions and a simulated food-logging agent. The agent here is fake:
// deterministic keyword matching in the browser, standing in for a real one.
import { type Entry, type FoodLabel, NUTRIENTS, type Nutrient, type Nutrition, type Portion, type UsualMeal } from "./domain";

type Meal = Extract<Entry, { kind: "meal" }>;

export interface MealNutrition {
  values: Nutrition;
  /** Nutrients whose value includes an estimate. */
  estimated: Nutrient[];
  /** Nutrients known for some portions but not others: the value is the known sum, shown with a trailing "+". */
  incomplete: Nutrient[];
}

/** A meal's nutrition: the sum of its portions, or the totals it holds when it has none. */
export function mealNutrition(meal: Meal): MealNutrition {
  if (meal.portions.length === 0) {
    const values: Nutrition = { calories: meal.calories, protein: meal.protein, carbs: meal.carbs, fat: meal.fat };
    return { values, estimated: NUTRIENTS.map((n) => n.id).filter((n) => meal.estimates?.includes(n)), incomplete: [] };
  }
  return portionsNutrition(meal.portions);
}

export function portionsNutrition(portions: Portion[]): MealNutrition {
  const values: Nutrition = {};
  const estimated: Nutrient[] = [];
  const incomplete: Nutrient[] = [];
  for (const { id } of NUTRIENTS) {
    const known = portions.filter((p) => p[id] !== undefined);
    // Unknown is not zero: a nutrient no portion records stays unknown.
    if (known.length === 0) continue;
    values[id] = Math.round(known.reduce((sum, p) => sum + (p[id] ?? 0), 0));
    if (known.some((p) => p.estimated)) estimated.push(id);
    if (known.length < portions.length) incomplete.push(id);
  }
  return { values, estimated, incomplete };
}

export function labelCount(meal: Meal, label: FoodLabel): number {
  return meal.portions.filter((p) => p.labels.includes(label)).length;
}

// ---- The simulated agent ----

interface Food {
  words: string[];
  portion: Portion;
}

const p = (food: string, amount: string, calories: number, protein: number, carbs: number, fat: number, labels: FoodLabel[] = []): Portion => ({
  food,
  amount,
  calories,
  protein,
  carbs,
  fat,
  labels,
});

const FOODS: Food[] = [
  { words: ["chicken"], portion: p("Grilled chicken", "about 4 oz", 190, 35, 0, 4) },
  { words: ["salmon"], portion: p("Salmon", "about 150 g", 310, 33, 0, 19) },
  { words: ["steak", "beef"], portion: p("Steak", "about 6 oz", 410, 46, 0, 24) },
  { words: ["tofu"], portion: p("Tofu", "about 150 g", 180, 19, 4, 11, ["legume"]) },
  { words: ["brown rice"], portion: p("Brown rice", "about 1 cup", 215, 5, 45, 2, ["wholeGrain"]) },
  { words: ["rice"], portion: p("White rice", "about 1 cup", 205, 4, 45, 0) },
  { words: ["beans", "lentil"], portion: p("Black beans", "½ cup", 115, 8, 20, 0, ["legume"]) },
  { words: ["burrito", "tortilla", "wrap"], portion: p("Flour tortilla", "1 large", 300, 8, 50, 8, ["ultraProcessed"]) },
  { words: ["salsa"], portion: p("Tomato salsa", "¼ cup", 20, 1, 4, 0, ["vegetable"]) },
  { words: ["guac", "avocado"], portion: p("Guacamole", "¼ cup", 90, 1, 5, 8, ["vegetable"]) },
  { words: ["cheese"], portion: p("Cheese", "¼ cup", 110, 6, 1, 9) },
  { words: ["salad", "greens", "lettuce"], portion: p("Mixed greens", "2 cups", 20, 2, 4, 0, ["vegetable"]) },
  { words: ["broccoli"], portion: p("Broccoli", "1 cup", 55, 4, 11, 1, ["vegetable"]) },
  { words: ["veg", "vegetables"], portion: p("Roast vegetables", "1 cup", 90, 2, 12, 4, ["vegetable"]) },
  { words: ["oats", "porridge", "oatmeal"], portion: p("Rolled oats", "½ cup dry", 150, 5, 27, 3, ["wholeGrain"]) },
  { words: ["yoghurt", "yogurt"], portion: p("Greek yoghurt", "170 g", 100, 17, 6, 0) },
  { words: ["berries", "blueberr", "strawberr"], portion: p("Mixed berries", "½ cup", 40, 1, 10, 0, ["fruit"]) },
  { words: ["banana"], portion: p("Banana", "1 medium", 105, 1, 27, 0, ["fruit"]) },
  { words: ["apple"], portion: p("Apple", "1 medium", 95, 0, 25, 0, ["fruit"]) },
  { words: ["egg"], portion: p("Eggs", "2 large", 140, 12, 1, 10) },
  { words: ["toast", "bread"], portion: p("Wholegrain toast", "2 slices", 160, 8, 28, 2, ["wholeGrain"]) },
  { words: ["pasta", "spaghetti"], portion: p("Pasta", "about 2 cups cooked", 400, 14, 80, 2) },
  { words: ["pizza"], portion: p("Pizza", "2 slices", 570, 24, 70, 22, ["ultraProcessed"]) },
  { words: ["granola bar", "protein bar"], portion: p("Granola bar", "1 bar", 190, 3, 29, 7, ["ultraProcessed"]) },
  { words: ["crisps", "chips"], portion: p("Crisps", "small bag", 160, 2, 15, 10, ["ultraProcessed"]) },
];

export type AgentReply =
  /** A clarifying question: asked only when the answer materially changes the estimate. */
  | { kind: "question"; key: string; question: string; options: { label: string; factor: number }[] }
  | { kind: "portions"; portions: Portion[]; usualMealId?: string; note: string };

const RICE_OPTIONS = [
  { label: "About a cup", factor: 1 },
  { label: "About 1½ cups", factor: 1.5 },
  { label: "2 cups or more", factor: 2 },
];

function scale(portion: Portion, factor: number, amount: string): Portion {
  const n = (v: number | undefined) => (v === undefined ? undefined : Math.round(v * factor));
  return { ...portion, amount, calories: n(portion.calories), protein: n(portion.protein), carbs: n(portion.carbs), fat: n(portion.fat), estimated: true };
}

/** Whether a description names any food the simulated agent knows. */
export function mentionsFood(text: string): boolean {
  const t = text.toLowerCase();
  return FOODS.some((f) => f.words.some((w) => new RegExp(`\\b${w}`).test(t)));
}

export function recognizeUsualMeal(text: string, usualMeals: UsualMeal[]): UsualMeal | undefined {
  const t = text.toLowerCase();
  return usualMeals.find((u) => [u.name, ...u.aliases].some((a) => t.includes(a.toLowerCase())));
}

/**
 * Simulates the agent turning a description into portions. `answers` holds the
 * person's replies to earlier clarifying questions, keyed by question.
 */
export function simulateAgent(text: string, usualMeals: UsualMeal[], answers: Record<string, number>): AgentReply {
  const t = text.toLowerCase();
  const usual = recognizeUsualMeal(t, usualMeals);
  let portions: Portion[];
  if (usual) {
    // The usual meal's portions as saved: the person's own values, and the agent's estimates still marked ≈ until edited.
    portions = structuredClone(usual.portions);
  } else {
    portions = [];
    const used = new Set<string>();
    for (const f of FOODS) {
      const hit = f.words.find((w) => new RegExp(`\\b${w}`).test(t));
      if (!hit || used.has(f.portion.food)) continue;
      // "brown rice" should not also add white rice, and a bowl has no tortilla.
      if ((f.portion.food === "White rice" && used.has("Brown rice")) || (f.portion.food === "Flour tortilla" && t.includes("bowl"))) continue;
      used.add(f.portion.food);
      portions.push({ ...structuredClone(f.portion), estimated: true });
    }
  }

  // Rice swings the estimate a lot, so ask when the amount is unclear.
  const mentionsRice = t.includes("rice");
  const extra = /extra rice|more rice|double rice/.test(t);
  const amountGiven = /\d|cup|gram|\bg\b|half|small|large/.test(t.replace(/burrito|bowl/g, ""));
  if (mentionsRice && (extra || (!usual && !amountGiven))) {
    const factor = answers.rice;
    if (factor === undefined) {
      return { kind: "question", key: "rice", question: "About a cup of rice, or more?", options: RICE_OPTIONS };
    }
    const label = RICE_OPTIONS.find((o) => o.factor === factor)?.label.toLowerCase() ?? "about a cup";
    portions = portions.map((x) => (/rice/i.test(x.food) ? scale(x, factor, label) : x));
  }

  if (portions.length === 0) {
    return {
      kind: "portions",
      portions: [{ food: text.trim() || "Meal", amount: "1 plate", calories: 600, protein: 25, carbs: 60, fat: 25, labels: [], estimated: true }],
      note: "I couldn't break that down, so this is a rough single-portion estimate. Correct it or add portions.",
    };
  }
  return {
    kind: "portions",
    portions,
    usualMealId: usual?.id,
    note: usual
      ? `Recognized your usual “${usual.name}” and used its portions${extra ? ", with the extra rice" : ""}.${portions.some((x) => x.estimated) ? " Values still marked ≈ are estimates until you change them." : ""}`
      : `Broke it into ${portions.length} portion${portions.length === 1 ? "" : "s"}. Estimates are marked ≈; change any of them.`,
  };
}
