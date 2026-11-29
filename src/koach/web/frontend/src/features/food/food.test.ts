import { describe, expect, it } from "vitest";
import { type Drink, type Meal, drinkDetail, mealDetail, nutrientText } from "./food";

const totals = {
  calories: null,
  protein: null,
  carbs: null,
  fat: null,
  fibre_g: null,
  sugar_g: null,
  saturated_fat_g: null,
  sodium_mg: null,
  estimated: [],
  incomplete: [],
};

function meal(overrides: Partial<Meal["totals"]>, portions = 0): Meal {
  return {
    description: "Bowl",
    usual_meal_id: null,
    portions: Array.from({ length: portions }, (_, i) => ({
      id: `00000000-0000-4000-8000-00000000000${i}`,
      food: "Food",
      amount: null,
      calories: null,
      protein: null,
      carbs: null,
      fat: null,
      fibre_g: null,
      sugar_g: null,
      saturated_fat_g: null,
      sodium_mg: null,
      labels: [],
      estimated: [],
    })),
    totals: { ...totals, ...overrides },
  };
}

describe("mealDetail", () => {
  it("marks an estimated, incomplete sum with ≈ and a trailing plus", () => {
    const detail = mealDetail(
      meal(
        { calories: "650", protein: "40", estimated: ["calories"], incomplete: ["calories"] },
        2,
      ),
    );
    expect(detail).toBe("≈ 650+ kcal · 40 g protein · 2 portions");
  });

  it("leaves out an unknown nutrient rather than showing 0", () => {
    expect(mealDetail(meal({ calories: "800" }))).toBe("800 kcal · totals only");
    expect(mealDetail(meal({}))).toBe("totals only");
  });
});

describe("nutrientText", () => {
  it("names the four R2 nutrients with their units, sodium in mg", () => {
    const t = {
      ...totals,
      fibre_g: "8",
      sugar_g: "12.5",
      saturated_fat_g: "3",
      sodium_mg: "1250",
      estimated: ["sodium_mg"],
      incomplete: ["fibre_g"],
    };
    expect(nutrientText(t, "fibre_g")).toBe("8+ g fibre");
    expect(nutrientText(t, "sugar_g")).toBe("12.5 g sugar");
    expect(nutrientText(t, "saturated_fat_g")).toBe("3 g saturated fat");
    expect(nutrientText(t, "sodium_mg")).toBe("≈ 1,250 mg sodium");
  });
});

describe("drinkDetail", () => {
  const drink = (volume_ml: string | null, calories: string | null): Drink => ({
    what: "Latte",
    volume_ml,
    calories,
    estimated: [],
  });

  it("shows the amount in the profile's units", () => {
    expect(drinkDetail(drink("354.8823547500", null), "us")).toBe("12 fl oz");
    expect(drinkDetail(drink("330", "0"), "metric")).toBe("330 ml · 0 kcal");
  });

  it("says nothing is recorded instead of 0", () => {
    expect(drinkDetail(drink(null, null), "us")).toBe("Amount not recorded");
  });
});
