import { FOOD_LABELS, type FoodLabel, NUTRIENTS, type Nutrient, type PortionOut } from "./food";

/** A portion as typed: numbers stay strings so blank stays distinct from 0 (1.1). */
export type PortionDraft = {
  id: string;
  food: string;
  amount: string;
  nutrition: Record<Nutrient, string>;
  labels: FoodLabel[];
  estimated: string[];
  /** The portion as stored, for an edit; absent for a new one. */
  saved?: PortionOut;
};

const blank = (value: string | null | undefined) => value ?? "";

export function portionDraft(portion: PortionOut): PortionDraft {
  return {
    id: portion.id,
    food: portion.food,
    amount: blank(portion.amount),
    nutrition: {
      calories: blank(portion.calories),
      protein: blank(portion.protein),
      carbs: blank(portion.carbs),
      fat: blank(portion.fat),
    },
    labels: [...portion.labels],
    estimated: [...portion.estimated],
    saved: portion,
  };
}

export function emptyPortion(): PortionDraft {
  return {
    id: crypto.randomUUID(),
    food: "",
    amount: "",
    nutrition: { calories: "", protein: "", carbs: "", fat: "" },
    labels: [],
    estimated: [],
  };
}

/** A typed number as the API takes it: "" is unknown, commas are dropped. */
export function amount(text: string): string | null {
  const trimmed = text.trim().replace(/,/g, "");
  return trimmed === "" ? null : trimmed;
}

export const sameNumber = (typed: string, saved: string | null) => {
  const value = amount(typed);
  return value === null ? saved === null : saved !== null && Number(value) === Number(saved);
};

/** The fields of a new portion, without the ones left blank. */
export function newPortion(draft: PortionDraft) {
  return {
    food: draft.food.trim(),
    amount: draft.amount.trim() || null,
    ...Object.fromEntries(NUTRIENTS.map(({ id }) => [id, amount(draft.nutrition[id])])),
    labels: FOOD_LABELS.map((l) => l.id).filter((id) => draft.labels.includes(id)),
  };
}

/**
 * A portion of an edited list: only what the person changed, so an estimate they
 * left alone keeps its mark (constitution 1.5).
 */
export function portionEdit(draft: PortionDraft): Record<string, unknown> {
  const saved = draft.saved;
  if (!saved) return { id: draft.id, ...newPortion(draft) };
  const edit: Record<string, unknown> = { id: draft.id };
  if (draft.food.trim() !== saved.food) edit.food = draft.food.trim();
  if ((draft.amount.trim() || null) !== saved.amount) edit.amount = draft.amount.trim() || null;
  for (const { id } of NUTRIENTS) {
    if (!sameNumber(draft.nutrition[id], saved[id])) edit[id] = amount(draft.nutrition[id]);
  }
  const labels = FOOD_LABELS.map((l) => l.id).filter((id) => draft.labels.includes(id));
  if ([...labels].sort().join() !== [...saved.labels].sort().join()) edit.labels = labels;
  return edit;
}

/** Whether a value still shows as the estimate it was saved as. */
export function stillEstimated(draft: PortionDraft, column: "amount" | Nutrient): boolean {
  const saved = draft.saved;
  if (!saved?.estimated.includes(column)) return false;
  if (column === "amount") return (draft.amount.trim() || null) === saved.amount;
  return sameNumber(draft.nutrition[column], saved[column]);
}

/** Drafts with a food; a row left without one is not a portion. */
export function filled(drafts: PortionDraft[]): PortionDraft[] {
  return drafts.filter((draft) => draft.food.trim() !== "");
}
