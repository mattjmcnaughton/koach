import { describe, expect, it } from "vitest";
import {
  type Template,
  type TemplateExerciseDraft,
  emptyTarget,
  exercisesIn,
  parseReps,
  repsText,
  templateDrafts,
  templateSummary,
} from "./templates";
import type { Exercise } from "./training";

const squat: Exercise = {
  id: "00000000-0000-4000-8000-000000000001",
  name: "Back squat",
  load_convention: "total",
  unit: "lb",
  measured_by: "reps",
  seeded: true,
};
const plank: Exercise = {
  ...squat,
  id: "00000000-0000-4000-8000-000000000002",
  name: "Plank",
  measured_by: "time",
};
const library = new Map([squat, plank].map((x) => [x.id, x]));

const draft = (exerciseId: string, ...sets: Partial<ReturnType<typeof emptyTarget>>[]) =>
  [
    { key: "x", exerciseId, sets: sets.map((s) => ({ ...emptyTarget(), ...s })) },
  ] as TemplateExerciseDraft[];

describe("parseReps", () => {
  it.each([
    ["5", { amrap: false, reps_min: 5, reps_max: 5 }],
    ["8-12", { amrap: false, reps_min: 8, reps_max: 12 }],
    ["8 – 12", { amrap: false, reps_min: 8, reps_max: 12 }],
    ["5+", { amrap: true, reps_min: 5 }],
    ["AMRAP", { amrap: true }],
    ["max", { amrap: true }],
  ])("reads %s", (text, reps) => expect(parseReps(text)).toEqual(reps));

  it.each(["", "five", "5-", "-5", "5.5"])("refuses %j", (text) =>
    expect(parseReps(text)).toBeNull(),
  );

  it("writes back what it reads", () => {
    for (const text of ["5", "8–12", "5+", "AMRAP"])
      expect(repsText({ amrap: false, reps_min: null, reps_max: null, ...parseReps(text) })).toBe(
        text,
      );
  });
});

describe("exercisesIn", () => {
  it("sends reps, load in the exercise's unit and rest, leaving a blank load unstated", () => {
    expect(
      exercisesIn(
        draft(squat.id, { type: "warm_up", amount: "5", rest: "60" }, { amount: "5", load: "135" }),
        library,
      ),
    ).toEqual([
      {
        exercise_id: squat.id,
        sets: [
          { set_type: "warm_up", amrap: false, reps_min: 5, reps_max: 5, rest_seconds: 60 },
          {
            set_type: "working",
            amrap: false,
            reps_min: 5,
            reps_max: 5,
            load: { value: "135", unit: "lb" },
          },
        ],
      },
    ]);
  });

  it("sends seconds for a time exercise, never reps", () => {
    expect(exercisesIn(draft(plank.id, { amount: "45" }), library)).toEqual([
      {
        exercise_id: plank.id,
        sets: [{ set_type: "working", amrap: false, duration_seconds: 45 }],
      },
    ]);
  });

  it.each([
    [draft(squat.id, { amount: "" }), /give reps/],
    [draft(squat.id, { amount: "0" }), /give reps/],
    [draft(squat.id, { amount: "12-8" }), /fewest reps come first/],
    [draft(plank.id, { amount: "" }), /give the seconds/],
    [draft(squat.id, { amount: "5", load: "-1" }), /0 or more/],
    [draft("missing", { amount: "5" }), /Choose an exercise/],
    [[{ key: "x", exerciseId: squat.id, sets: [] }], /at least one set/],
  ])("names the problem", (drafts, problem) =>
    expect(exercisesIn(drafts as TemplateExerciseDraft[], library)).toMatch(problem),
  );

  it("resends an untouched load in kg exactly, and a changed one as typed", () => {
    const saved = { text: "135", kg: "61.23496995", unit: "lb" as const };
    const [same] = exercisesIn(
      draft(squat.id, { amount: "5", load: "135", savedLoad: saved }),
      library,
    ) as { sets: { load?: unknown }[] }[];
    expect(same.sets[0].load).toEqual({ value: "61.23496995", unit: "kg" });
    const [changed] = exercisesIn(
      draft(squat.id, { amount: "5", load: "140", savedLoad: saved }),
      library,
    ) as { sets: { load?: unknown }[] }[];
    expect(changed.sets[0].load).toEqual({ value: "140", unit: "lb" });
  });

  it("sends a load as typed once its exercise is one in another unit", () => {
    const kgSquat = { ...squat, id: "00000000-0000-4000-8000-000000000009", unit: "kg" as const };
    const [moved] = exercisesIn(
      draft(kgSquat.id, {
        amount: "5",
        load: "135",
        savedLoad: { text: "135", kg: "61.23496995", unit: "lb" },
      }),
      new Map([[kgSquat.id, kgSquat]]),
    ) as { sets: { load?: unknown }[] }[];
    expect(moved.sets[0].load).toEqual({ value: "135", unit: "kg" });
  });
});

const target = {
  set_type: "working" as const,
  reps_min: 5,
  reps_max: 5,
  amrap: false,
  duration_seconds: null,
  distance_m: null,
  load_kind: "absolute" as const,
  load_kg: "61.23496995",
  load_percent: null,
  rest_seconds: 180,
};
const strengthA: Template = {
  id: "t",
  name: "Strength A",
  activity_type: "strength",
  created_at: "2026-11-29T12:00:00Z",
  exercises: [
    {
      exercise_id: squat.id,
      sets: [
        { ...target, set_type: "warm_up", load_kind: null, load_kg: null },
        target,
        target,
        target,
      ],
    },
    {
      exercise_id: plank.id,
      sets: [
        {
          ...target,
          reps_min: null,
          reps_max: null,
          duration_seconds: 45,
          load_kind: null,
          load_kg: null,
        },
      ],
    },
  ],
};

describe("templateSummary", () => {
  it("names the first exercise's working sets and their shared load", () => {
    expect(templateSummary(strengthA, library)).toBe("2 exercises · Back squat 3×5 @ 135 lb");
  });

  it("leaves the load out when the working sets differ", () => {
    const pyramid: Template = {
      ...strengthA,
      exercises: [{ exercise_id: squat.id, sets: [target, { ...target, load_kg: "70" }] }],
    };
    expect(templateSummary(pyramid, library)).toBe("1 exercise · Back squat 2×5");
  });

  it("says when there are no exercises", () => {
    expect(templateSummary({ ...strengthA, exercises: [] }, library)).toBe("No exercises yet");
  });
});

describe("templateDrafts", () => {
  it("reads a template back as it was typed, and saves it unchanged", () => {
    const drafts = templateDrafts(strengthA, library);
    expect(drafts[0].sets.map((s) => [s.type, s.amount, s.load, s.rest])).toEqual([
      ["warm_up", "5", "", "180"],
      ["working", "5", "135", "180"],
      ["working", "5", "135", "180"],
      ["working", "5", "135", "180"],
    ]);
    expect(drafts[1].sets[0].amount).toBe("45");
    const [again] = exercisesIn(drafts, library) as { sets: { load?: unknown }[] }[];
    expect(again.sets[1].load).toEqual({ value: "61.23496995", unit: "kg" });
  });
});
