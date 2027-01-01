import type { SetTargetOut } from "@/features/training/templates";
import type { Exercise } from "@/features/training/training";
import type { RecordedSet } from "@/features/training/training";
import { describe, expect, it } from "vitest";
import { type Workout, changedLoad, planParts, recordedLoad, targetsLine } from "./planText";

const squat: Exercise = {
  id: "sq",
  name: "Back squat",
  unit: "lb",
  load_convention: "total",
  measured_by: "reps",
  seeded: false,
  seed_key: null,
  form_cues: [],
  form_cues_own: false,
};
const set = (load_kg: string | null) =>
  ({ set_type: "working", reps_min: 5, reps_max: 5, load_kg }) as unknown as SetTargetOut;

describe("plan lines carry the exercise's unit once", () => {
  it("adds the unit after a shared load, converted from kg", () => {
    expect(targetsLine([set("100"), set("100"), set("100")], squat, "us")).toBe("3 × 5 @ 220 lb");
  });

  it("splits the load with its unit for the plan's rows", () => {
    const workout = { exercises: [{ exercise_id: "sq", sets: [set("100"), set("100")] }] };
    expect(planParts(workout as unknown as Workout, new Map([["sq", squat]]), "us")).toEqual([
      { name: "Back squat", amount: "2 × 5", load: "220 lb" },
    ]);
  });

  it("names no unit without a load", () => {
    expect(targetsLine([set(null)], squat, "us")).toBe("1 × 5");
  });
});

describe("a planned load reads to what can be loaded, a recorded one as recorded (redesign 22)", () => {
  // 100 kg is 220.46 lb: a barbell's plan reads 220 lb.
  const target = set("100");
  const did = (load_kg: string) => ({ load_kg }) as unknown as RecordedSet;

  it("reads a set that kept the plan's load as planned, and not changed", () => {
    expect(recordedLoad(did("100"), target, squat)).toBe("220");
    expect(changedLoad(did("100"), target, squat)).toBe(false);
  });

  it("takes typing the figure shown as no change", () => {
    // 220 lb typed is stored as 99.79 kg, short of the plan's 100 kg.
    expect(recordedLoad(did("99.7903214"), target, squat)).toBe("220");
    expect(changedLoad(did("99.7903214"), target, squat)).toBe(false);
  });

  it("shows a different load as recorded, unrounded, and changed", () => {
    // 222.5 lb would round to 220 or 225; what was lifted reads as lifted.
    expect(recordedLoad(did("100.9243649"), target, squat)).toBe("222.5");
    expect(changedLoad(did("100.9243649"), target, squat)).toBe(true);
  });
});
