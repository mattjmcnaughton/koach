import type { SetTargetOut } from "@/features/training/templates";
import type { Exercise } from "@/features/training/training";
import { describe, expect, it } from "vitest";
import { type Workout, planParts, targetsLine } from "./planText";

const squat: Exercise = {
  id: "sq",
  name: "Back squat",
  unit: "lb",
  load_convention: "total",
  measured_by: "reps",
  seeded: false,
};
const set = (load_kg: string | null) =>
  ({ set_type: "working", reps_min: 5, reps_max: 5, load_kg }) as unknown as SetTargetOut;

describe("plan lines carry the exercise's unit once", () => {
  it("adds the unit after a shared load, converted from kg", () => {
    expect(targetsLine([set("100"), set("100"), set("100")], squat, "us")).toBe("3 × 5 @ 220.5 lb");
  });

  it("splits the load with its unit for the plan's rows", () => {
    const workout = { exercises: [{ exercise_id: "sq", sets: [set("100"), set("100")] }] };
    expect(planParts(workout as unknown as Workout, new Map([["sq", squat]]), "us")).toEqual([
      { name: "Back squat", amount: "2 × 5", load: "220.5 lb" },
    ]);
  });

  it("names no unit without a load", () => {
    expect(targetsLine([set(null)], squat, "us")).toBe("1 × 5");
  });
});
