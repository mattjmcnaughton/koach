import { describe, expect, it } from "vitest";
import { portionDraft, portionEdit } from "./portions";

const saved = {
  id: "00000000-0000-4000-8000-000000000001",
  food: "Grilled chicken",
  amount: "about 4 oz",
  calories: "180.0",
  protein: "32",
  carbs: null,
  fat: "7",
  fibre_g: null,
  sugar_g: null,
  saturated_fat_g: null,
  sodium_mg: null,
  labels: ["legume" as const, "vegetable" as const],
  estimated: ["calories", "protein"],
};

// Only what the person changed is sent, so an estimate they left alone keeps
// its mark (constitution 1.5).
describe("portionEdit", () => {
  it("sends only the ID for an untouched portion, however its numbers are written", () => {
    const draft = portionDraft(saved);
    draft.nutrition.calories = "180";
    draft.labels = ["vegetable", "legume"];
    expect(portionEdit(draft)).toEqual({ id: saved.id });
  });

  it("sends a changed value, and a cleared one as null", () => {
    const draft = portionDraft(saved);
    draft.nutrition.protein = "30";
    draft.nutrition.fat = " ";
    expect(portionEdit(draft)).toEqual({ id: saved.id, protein: "30", fat: null });
  });

  it("edits the four R2 nutrients like the rest", () => {
    const draft = portionDraft({ ...saved, sodium_mg: "420", estimated: ["sodium_mg"] });
    expect(draft.nutrition.sodium_mg).toBe("420");
    draft.nutrition.fibre_g = "6";
    expect(portionEdit(draft)).toEqual({ id: saved.id, fibre_g: "6" });
  });
});
