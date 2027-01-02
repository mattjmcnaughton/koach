import { describe, expect, it } from "vitest";
import {
  type Exercise,
  type Session,
  displayLoad,
  draftsOf,
  emptySet,
  readLoad,
  recordLine,
  sessionDetail,
  setsIn,
} from "./training";

const bench: Exercise = {
  id: "00000000-0000-4000-8000-000000000001",
  name: "Bench press",
  load_convention: "total",
  unit: "lb",
  measured_by: "reps",
  seeded: true,
  seed_key: null,
  form_cues: [],
  form_cues_own: false,
};
const pullUp: Exercise = {
  ...bench,
  id: "00000000-0000-4000-8000-000000000002",
  name: "Pull-up",
  load_convention: "bodyweight_plus",
};
const plank: Exercise = {
  ...bench,
  id: "00000000-0000-4000-8000-000000000003",
  name: "Plank",
  measured_by: "time",
};
const library = new Map([bench, pullUp, plank].map((x) => [x.id, x]));

describe("setsIn", () => {
  it("leaves blank sets out and blank fields unknown, never 0", () => {
    const sets = setsIn(
      [
        {
          key: "a",
          exerciseId: bench.id,
          sets: [
            { ...emptySet(), amount: "5", load: "" },
            emptySet(),
            { ...emptySet(), amount: "", load: "1,135" },
          ],
        },
      ],
      library,
    );
    expect(sets).toEqual([
      { exercise_id: bench.id, set_type: "working", reps: 5 },
      { exercise_id: bench.id, set_type: "working", load: { value: "1135", unit: "lb" } },
    ]);
  });

  it("sends Bodyweight as a load of 0 and a time exercise's amount as seconds", () => {
    const sets = setsIn(
      [
        {
          key: "a",
          exerciseId: pullUp.id,
          sets: [{ ...emptySet(), amount: "8", bodyweight: true }],
        },
        { key: "b", exerciseId: plank.id, sets: [{ ...emptySet(), amount: "45" }] },
      ],
      library,
    );
    expect(sets).toEqual([
      { exercise_id: pullUp.id, set_type: "working", reps: 8, load: { value: "0", unit: "lb" } },
      { exercise_id: plank.id, set_type: "working", duration_seconds: 45 },
    ]);
  });

  it("keeps a warm-up set's effort", () => {
    const [set] = setsIn(
      [
        {
          key: "a",
          exerciseId: bench.id,
          sets: [{ ...emptySet("warm_up"), amount: "10", load: "45", effort: "6" }],
        },
      ],
      library,
    );
    expect(set).toEqual({
      exercise_id: bench.id,
      set_type: "warm_up",
      reps: 10,
      load: { value: "45", unit: "lb" },
      effort: 6,
    });
  });
});

describe("draftsOf", () => {
  it("groups sets by exercise in order and reads loads back in the exercise's unit", () => {
    const set = {
      set_type: "working" as const,
      reps: 5,
      duration_seconds: null,
      distance_m: null,
      effort: null,
      estimated_one_rep_max_kg: null,
    };
    const session = {
      sets: [
        { ...set, exercise_id: bench.id, load_kg: "61.234969950" },
        { ...set, exercise_id: bench.id, load_kg: null },
        { ...set, exercise_id: pullUp.id, load_kg: "0" },
        { ...set, exercise_id: bench.id, load_kg: "20.411656650" },
      ],
    } as Session;
    const drafts = draftsOf(session, library);
    expect(drafts.map((d) => [d.exerciseId, d.sets.length])).toEqual([
      [bench.id, 2],
      [pullUp.id, 1],
      [bench.id, 1],
    ]);
    expect(drafts[0].sets.map((s) => s.load)).toEqual(["135", ""]);
    expect(drafts[1].sets[0]).toMatchObject({ bodyweight: true, load: "" });
    expect(drafts[2].sets[0].load).toBe("45");
  });
});

describe("sessionDetail", () => {
  it("reads a ruck as its time, distance and pack weight, not as sets", () => {
    const ruck = {
      activity_type: "ruck",
      duration_seconds: 2700,
      distance_m: "4828.032",
      effort: null,
      // 35 lb, stored in kg.
      sets: [{ exercise_id: "ruck", set_type: "working", load_kg: "15.87573295" }],
    } as Session;
    expect(sessionDetail(ruck, "us")).toBe("45 min · 3 mi · 35 lb");
    // Distance left out is unknown, and left out of the line.
    expect(sessionDetail({ ...ruck, distance_m: null }, "metric")).toBe("45 min · 15.9 kg");
    // A strength session still counts its sets.
    expect(sessionDetail({ ...ruck, activity_type: "strength", distance_m: null }, "us")).toBe(
      "1 exercise · 1 working set · 45 min",
    );
  });
});

describe("a ruck in a strength workout", () => {
  const ruck = { ...bench, id: "ruck", measured_by: "distance", seed_key: "ruck" } as Exercise;
  const withRuck = new Map([[ruck.id, ruck]]);

  it("sends typed minutes as seconds with the pack weight, and keeps a distance as read", () => {
    const set = { ...emptySet(), amount: "45", load: "35" };
    expect(setsIn([{ key: "k", exerciseId: ruck.id, sets: [set] }], withRuck)).toEqual([
      {
        exercise_id: ruck.id,
        set_type: "working",
        duration_seconds: 2700,
        load: { value: "35", unit: "lb" },
      },
    ]);
    const session = {
      sets: [
        {
          exercise_id: ruck.id,
          set_type: "working",
          reps: null,
          duration_seconds: 3600,
          distance_m: "5632.704",
          load_kg: null,
          effort: null,
        },
      ],
    } as unknown as Session;
    const drafts = draftsOf(session, withRuck);
    expect(drafts[0].sets[0].amount).toBe("60");
    expect(setsIn(drafts, withRuck)[0]).toMatchObject({
      duration_seconds: 3600,
      distance: { value: "5632.704", unit: "m" },
    });
  });
});

describe("setsIn(draftsOf(session))", () => {
  it("resends a recorded session's sets unchanged, even loads that don't round-trip", () => {
    const set = {
      reps: null,
      duration_seconds: null,
      distance_m: null,
      load_kg: null,
      effort: null,
      estimated_one_rep_max_kg: null,
    };
    const session = {
      sets: [
        // 100 kg on an lb exercise shows as 220.46 lb, which is 99.99897 kg.
        { ...set, exercise_id: bench.id, set_type: "working", reps: 1, load_kg: "100.000000" },
        // Every value unknown, as an agent may record "a set of bench".
        { ...set, exercise_id: bench.id, set_type: "working" },
        { ...set, exercise_id: bench.id, set_type: "warm_up", reps: 10, effort: 4 },
      ],
    } as Session;
    const drafts = draftsOf(session, library);
    expect(drafts[0].sets[0].load).toBe("220.46");
    expect(setsIn(drafts, library)).toEqual([
      {
        exercise_id: bench.id,
        set_type: "working",
        reps: 1,
        load: { value: "100.000000", unit: "kg" },
      },
      { exercise_id: bench.id, set_type: "working" },
      { exercise_id: bench.id, set_type: "warm_up", reps: 10, effort: 4 },
    ]);
  });

  it("sends a load the person retyped in the exercise's unit", () => {
    const session = {
      sets: [
        {
          exercise_id: bench.id,
          set_type: "working",
          reps: 1,
          duration_seconds: null,
          distance_m: null,
          load_kg: "100.000000",
          effort: null,
          estimated_one_rep_max_kg: null,
        },
      ],
    } as Session;
    const drafts = draftsOf(session, library);
    drafts[0].sets[0].load = "225";
    expect(setsIn(drafts, library)[0].load).toEqual({ value: "225", unit: "lb" });
  });
});

describe("recordLine", () => {
  const record = { amount: null, sets: null, load_kg: null, local_date: "2026-11-28" };

  it("reads a rep record as at least that many reps, in the exercise's unit", () => {
    expect(
      recordLine({ ...record, kind: "reps", amount: "5", load_kg: "61.23496995" }, bench),
    ).toEqual({ label: "5+ reps", value: "135 lb · Nov 28" });
    expect(recordLine({ ...record, kind: "reps", amount: "1", load_kg: "0" }, pullUp)).toEqual({
      label: "1+ rep",
      value: "Bodyweight · Nov 28",
    });
  });

  it("reads a carry's load for a distance per hand, and its longest set", () => {
    const carry: Exercise = {
      ...bench,
      name: "Farmer's carry",
      unit: "kg",
      measured_by: "distance",
      load_convention: "per_hand",
    };
    expect(recordLine({ ...record, kind: "load_for", amount: "40", load_kg: "32" }, carry)).toEqual(
      {
        label: "40+ m",
        value: "32 kg per hand · Nov 28",
      },
    );
    expect(recordLine({ ...record, kind: "longest", amount: "60.000000" }, carry)).toEqual({
      label: "Longest set",
      value: "60 m · Nov 28",
    });
  });
});

describe("readLoad", () => {
  it("reads a load to one decimal while inputs keep two", () => {
    // 100 kg on an lb exercise: a person reads 220.5 lb; the input keeps 220.46.
    expect(readLoad("100", "lb")).toBe("220.5");
    expect(displayLoad("100", "lb")).toBe("220.46");
    expect(readLoad("61.25", "kg")).toBe("61.3");
    expect(readLoad("102.5", "kg")).toBe("102.5");
  });
});
