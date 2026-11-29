import { apiFetch } from "@/lib/api";
import type { ApiResult } from "@/lib/api";
import type { components } from "@/lib/api.gen";

export type Entry = ApiResult<"/api/entries">["entries"][number];
export type Meal = components["schemas"]["MealOut"];
export type Drink = components["schemas"]["DrinkOut"];
export type PortionOut = components["schemas"]["PortionOut"];
export type Totals = components["schemas"]["TotalsOut"];
export type UsualMeal = components["schemas"]["UsualMealOut"];
export type FoodLabel = PortionOut["labels"][number];
export type Units = ApiResult<"/api/profile">["units"];
export type Nutrient =
  | "calories"
  | "protein"
  | "carbs"
  | "fat"
  | "fibre_g"
  | "sugar_g"
  | "saturated_fat_g"
  | "sodium_mg";

// The eight nutrients of a portion (FOOD-2), in the PRD's order, each with the
// unit it is typed and read in: kcal, grams, and milligrams for sodium. The
// last four join in R2.
export const NUTRIENTS: {
  id: Nutrient;
  label: string;
  unit: "kcal" | "g" | "mg";
  /** The label above a quarter-width field on a phone. */
  short?: string;
}[] = [
  { id: "calories", label: "Calories", unit: "kcal" },
  { id: "protein", label: "Protein", unit: "g" },
  { id: "carbs", label: "Carbs", unit: "g" },
  { id: "fat", label: "Fat", unit: "g" },
  { id: "fibre_g", label: "Fibre", unit: "g" },
  { id: "sugar_g", label: "Sugar", unit: "g" },
  { id: "saturated_fat_g", label: "Saturated fat", unit: "g", short: "Sat. fat" },
  { id: "sodium_mg", label: "Sodium", unit: "mg" },
];

/** No nutrient known: every field of a draft blank, unknown and never 0 (1.1). */
export const blankNutrients = (): Record<Nutrient, string> =>
  Object.fromEntries(NUTRIENTS.map(({ id }) => [id, ""])) as Record<Nutrient, string>;

export const FOOD_LABELS: { id: FoodLabel; label: string }[] = [
  { id: "vegetable", label: "Vegetable" },
  { id: "fruit", label: "Fruit" },
  { id: "whole_grain", label: "Whole grain" },
  { id: "legume", label: "Legume" },
  { id: "ultra_processed", label: "Ultra-processed" },
];

const ML_PER_FL_OZ = 29.5735295625;

/** The unit a drink's amount is typed and read in, from the profile's units. */
export function volumeUnit(units: Units): "ml" | "fl_oz" {
  return units === "us" ? "fl_oz" : "ml";
}

/** Millilitres in the person's unit, rounded for display only (D9). */
export function displayVolume(ml: string, units: Units): number {
  const value = Number(ml);
  return units === "us" ? Math.round((value / ML_PER_FL_OZ) * 10) / 10 : Math.round(value);
}

function number(value: string): string {
  return Number(value).toLocaleString("en-US", { maximumFractionDigits: 1 });
}

/** "≈ 650+ kcal": ≈ for an estimate, + for a sum with an unknown part (TDD 9). */
export function nutrientText(totals: Totals, nutrient: Nutrient): string | null {
  const value = totals[nutrient];
  if (value == null) return null;
  const approx = totals.estimated.includes(nutrient) ? "≈ " : "";
  const plus = totals.incomplete.includes(nutrient) ? "+" : "";
  const { label, unit: u } = NUTRIENTS.find((n) => n.id === nutrient) ?? NUTRIENTS[0];
  const unit = u === "kcal" ? " kcal" : ` ${u} ${label.toLowerCase()}`;
  return `${approx}${number(value)}${plus}${unit}`;
}

/** A meal's line in the log: calories, protein, and how it was recorded. */
export function mealDetail(meal: Meal): string {
  const parts = (["calories", "protein"] as const)
    .map((n) => nutrientText(meal.totals, n))
    .filter((text): text is string => text !== null);
  const count = meal.portions.length;
  parts.push(count ? `${count} portion${count === 1 ? "" : "s"}` : "totals only");
  return parts.join(" · ");
}

/** A drink's line in the log; "Amount not recorded" when nothing is known (1.1). */
export function drinkDetail(drink: Drink, units: Units): string {
  const parts: string[] = [];
  const mark = (column: string) => (drink.estimated.includes(column) ? "≈ " : "");
  if (drink.volume_ml != null) {
    const unit = units === "us" ? "fl oz" : "ml";
    parts.push(
      `${mark("volume_ml")}${number(String(displayVolume(drink.volume_ml, units)))} ${unit}`,
    );
  }
  if (drink.calories != null) parts.push(`${mark("calories")}${number(drink.calories)} kcal`);
  return parts.join(" · ") || "Amount not recorded";
}

/** The log row's title and line for a meal or drink; null for other kinds. */
export function foodRow(entry: Entry, units: Units): { title: string; detail: string } | null {
  if (entry.meal)
    return { title: entry.meal.description || "Meal", detail: mealDetail(entry.meal) };
  if (entry.drink)
    return { title: entry.drink.what || "Drink", detail: drinkDetail(entry.drink, units) };
  return null;
}

/**
 * The usual meals read, shared by the Food card and Today's chips. A short
 * staleTime lets the second to mount reuse the first's read (one request per
 * screen); a save invalidates it at once.
 */
export const usualMealsQuery = {
  queryKey: ["usual-meals"],
  queryFn: () => apiFetch("/api/usual-meals"),
  staleTime: 30_000,
} as const;
