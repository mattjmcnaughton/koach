import { describe, expect, it } from "vitest";
import { type CalorieDraft, adoptedLine, aimValue, feetAndInches, heightChange } from "./calories";

const empty: CalorieDraft = {
  birth_date: "",
  sex: "",
  height_cm: "",
  height_ft: "",
  height_in: "",
  activity_level: "",
  calorie_aim: "",
};

describe("height", () => {
  it("sends 5 ft 11 in as 71 in, which Koach keeps as 180.34 cm", () => {
    const draft = { ...empty, height_ft: "5", height_in: "11" };
    expect(heightChange(draft, empty, "us")).toEqual({ value: "71", unit: "in" });
  });

  it("adds tenths of an inch without float drift", () => {
    // 0.1 + 0.2 style sums: 5 ft 10.3 in is 70.3 in, not 70.30000000000001.
    const draft = { ...empty, height_ft: "5", height_in: "10.3" };
    expect(heightChange(draft, empty, "us")).toEqual({ value: "70.3", unit: "in" });
  });

  it("reads 180.34 cm back as 5 ft 11 in, and 182.88 cm as 6 ft 0 in", () => {
    expect(feetAndInches("180.34")).toEqual({ ft: "5", in: "11" });
    expect(feetAndInches("182.88")).toEqual({ ft: "6", in: "0" });
    // 182.8 cm is 71.97 in, which rounds to 72.0: 6 ft 0 in, never 5 ft 12 in.
    expect(feetAndInches("182.8")).toEqual({ ft: "6", in: "0" });
  });

  it("sends nothing while unchanged, null when cleared, and cm in metric", () => {
    const saved = { ...empty, height_cm: "180", height_ft: "5", height_in: "10.9" };
    expect(heightChange(saved, saved, "us")).toBeUndefined();
    expect(heightChange({ ...saved, height_ft: "", height_in: "" }, saved, "us")).toBeNull();
    expect(heightChange({ ...saved, height_cm: "181.5" }, saved, "metric")).toEqual({
      value: "181.5",
      unit: "cm",
    });
    expect(heightChange({ ...saved, height_cm: "tall" }, saved, "metric")).toBe("invalid");
  });
});

describe("calorie aim", () => {
  it("takes a typed minus sign, a plus and a blank", () => {
    expect(aimValue("−500")).toBe(-500);
    expect(aimValue("-500")).toBe(-500);
    expect(aimValue("+300")).toBe(300);
    expect(aimValue(" ")).toBeNull();
  });

  it("refuses fractions and anything past 2,000 either way", () => {
    expect(aimValue("-2000")).toBe(-2000);
    expect(aimValue("2001")).toBe("invalid");
    expect(aimValue("-2001")).toBe("invalid");
    expect(aimValue("-250.5")).toBe("invalid");
  });
});

describe("adopting", () => {
  const habit = (target: unknown) =>
    ({ habit_id: "h", title: "Calories", target }) as Parameters<typeof adoptedLine>[0];

  it("is about ± 150 with no target in force, and keeps one that is", () => {
    expect(adoptedLine(habit(null), 2200)).toBe("about 2,200 ± 150 kcal");
    expect(adoptedLine(habit({ value: "2400", direction: "at_most", tolerance: null }), 2200)).toBe(
      "at most 2,200 kcal",
    );
    expect(adoptedLine(habit({ value: "2400", direction: "about", tolerance: "100" }), 2200)).toBe(
      "about 2,200 ± 100 kcal",
    );
  });
});
