import { describe, expect, it } from "vitest";
import {
  type Template,
  type TemplateExerciseDraft,
  emptyTarget,
  exercisesIn,
  parseReps,
  percentLine,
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
  seed_key: null,
  form_cues: [],
  form_cues_own: false,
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
  id: "st",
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
      id: "we-squat",
      exercise_id: squat.id,
      sets: [
        { ...target, set_type: "warm_up", load_kind: null, load_kg: null },
        target,
        target,
        target,
      ],
    },
    {
      id: "we-plank",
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
    expect(templateSummary(strengthA, library, "us")).toBe(
      "2 exercises · Back squat 3 × 5 at 135 lb",
    );
  });

  it("leaves the load out when the working sets differ", () => {
    const pyramid: Template = {
      ...strengthA,
      exercises: [
        { id: "we-squat", exercise_id: squat.id, sets: [target, { ...target, load_kg: "70" }] },
      ],
    };
    expect(templateSummary(pyramid, library, "us")).toBe("1 exercise · Back squat 2 × 5");
  });

  it("reads a run as on Today, in the person's units with its pace", () => {
    const run: Exercise = {
      ...squat,
      id: "00000000-0000-4000-8000-000000000003",
      name: "Run",
      measured_by: "distance",
    };
    // 4 mi at 8:20–8:40/mi, stored as metres and seconds per km.
    const easy: Template = {
      ...strengthA,
      activity_type: "run",
      exercises: [
        {
          id: "we-run",
          exercise_id: run.id,
          sets: [
            {
              ...target,
              reps_min: null,
              reps_max: null,
              load_kind: null,
              load_kg: null,
              distance_m: "6437.376",
              pace_min_s_per_km: String(500 / 1.609344),
              pace_max_s_per_km: String(520 / 1.609344),
            },
          ],
        },
      ],
    };
    const withRun = new Map([...library, [run.id, run]]);
    expect(templateSummary(easy, withRun, "us")).toBe("4 mi at 8:20–8:40/mi");
    expect(templateSummary(easy, withRun, "metric")).toBe("6.44 km at 5:11–5:23/km");
    // A carry in a strength workout keeps its name, as a lift does.
    const carry = { ...run, name: "Farmer's carry" };
    const finisher: Template = { ...easy, activity_type: "strength" };
    expect(templateSummary(finisher, new Map([...library, [run.id, carry]]), "us")).toMatch(
      /^1 exercise · Farmer's carry 1 × /,
    );
  });

  it("says when there are no exercises", () => {
    expect(templateSummary({ ...strengthA, exercises: [] }, library, "us")).toBe(
      "No exercises yet",
    );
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

describe("percentage loads (TRN-7)", () => {
  const percent = { ...target, load_kind: "percent" as const, load_kg: null, load_percent: "75" };
  const lbSquat = { ...squat, unit: "lb" as const };

  it("reads the training max and rounds the load to 5 lb for display only", () => {
    // 75% of 215 lb is 161.25 lb, shown ≈ 160 lb (Q7 default).
    const line = percentLine(
      {
        ...percent,
        resolved: {
          basis: "training_max",
          basis_kg: "97.52235955",
          load_kg: "73.1417696625",
        },
      },
      lbSquat,
    );
    expect(line).toBe("75% of training max 215 lb ≈ 160 lb");
  });

  it("reads the estimated one-rep max, rounded to 2.5 kg", () => {
    const line = percentLine(
      {
        ...percent,
        load_percent: "80",
        resolved: { basis: "estimated_one_rep_max", basis_kg: "121.00", load_kg: "96.80" },
      },
      { ...squat, unit: "kg" },
    );
    expect(line).toBe("80% of 1RM 121 kg ≈ 97.5 kg");
  });

  it("reads an estimate kept to 0.01 kg to a tenth of a pound", () => {
    // 225 lb × 3 is 112.26 kg by Epley, which is 247.49 lb.
    const line = percentLine(
      {
        ...percent,
        load_percent: "80",
        resolved: { basis: "estimated_one_rep_max", basis_kg: "112.26", load_kg: "89.808" },
      },
      lbSquat,
    );
    expect(line).toBe("80% of 1RM 247.5 lb ≈ 200 lb");
  });

  it("rounds a dumbbell's load per hand to 2.5 lb, where a barbell's goes to 5 (redesign 22)", () => {
    // 70% of 55 lb is 38.5 lb: 37.5 per hand, though a barbell would read 40.
    const resolved = {
      basis: "estimated_one_rep_max" as const,
      basis_kg: "24.94758035",
      load_kg: "17.463306245",
    };
    const at70 = { ...percent, load_percent: "70", resolved };
    expect(percentLine(at70, { unit: "lb", load_convention: "per_hand" })).toBe(
      "70% of 1RM 55 lb ≈ 37.5 lb",
    );
    expect(percentLine(at70, lbSquat)).toBe("70% of 1RM 55 lb ≈ 40 lb");
  });

  it("says so when nothing is known, never a guess", () => {
    const unknown = { basis: null, basis_kg: null, load_kg: null };
    expect(percentLine({ ...percent, resolved: unknown }, lbSquat)).toBe(
      "75% of 1RM, no recent sets",
    );
  });

  it("sends a typed percentage as load_percent and reads it back as typed", () => {
    const lbLibrary = new Map([[lbSquat.id, lbSquat]]);
    const draft = {
      key: "e",
      exerciseId: lbSquat.id,
      sets: [{ ...emptyTarget(), amount: "5", load: "75%" }],
    };
    const [sent] = exercisesIn([draft], lbLibrary) as { sets: Record<string, unknown>[] }[];
    expect(sent.sets[0].load_percent).toBe("75");
    expect(sent.sets[0].load).toBeUndefined();
    const back = templateDrafts(
      { ...strengthA, exercises: [{ id: "we-squat", exercise_id: lbSquat.id, sets: [percent] }] },
      lbLibrary,
    );
    expect(back[0].sets[0].load).toBe("75%");
    expect(exercisesIn([{ ...draft, sets: [{ ...draft.sets[0], load: "120%" }] }], lbLibrary)).toBe(
      "Back squat, set 1: a percentage is above 0 and at most 100.",
    );
    expect(
      exercisesIn([{ ...draft, sets: [{ ...draft.sets[0], load: "33.33333%" }] }], lbLibrary),
    ).toBe("Back squat, set 1: a percentage has at most 4 decimal places.");
  });
});
