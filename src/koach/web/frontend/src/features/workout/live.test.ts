import type { SetTargetOut } from "@/features/training/templates";
import type { Exercise } from "@/features/training/training";
import { describe, expect, it } from "vitest";
import {
  type LiveWorkout,
  type Row,
  blocks,
  differs,
  historyGrid,
  lastText,
  recorded,
  resend,
  setText,
  setToSend,
  shown,
} from "./live";

const bench = {
  id: "bench",
  name: "Bench press",
  load_convention: "total",
  unit: "lb",
  measured_by: "reps",
  seeded: true,
  seed_key: null,
} as Exercise;

function target(id: string, extra: Partial<SetTargetOut> = {}): SetTargetOut {
  return {
    id,
    set_type: "working",
    reps_min: 5,
    reps_max: 5,
    amrap: false,
    duration_seconds: null,
    distance_m: null,
    load_kind: "absolute",
    // 175 lb, as the server stores it.
    load_kg: "79.3786647500",
    load_percent: null,
    rest_seconds: 120,
    ...extra,
  };
}

function live(targets: SetTargetOut[], sets: LiveWorkout["session"]["sets"] = []): LiveWorkout {
  return {
    session: { id: "s", sets, activity_type: "strength" },
    plan_item: { workout: { exercises: [{ exercise_id: "bench", sets: targets }] } },
    last_time: [],
  } as unknown as LiveWorkout;
}

describe("planned loads read to what can be loaded (redesign 22)", () => {
  // 100 kg is 220.46 lb.
  const t = target("a", { load_kg: "100" });
  const [row] = blocks(live([t]), [], (id) => id)[0].rows as [Row];
  const set = (load_kg: string) =>
    ({ load_kg, reps: 5, duration_seconds: null, distance_m: null }) as Parameters<
      typeof recorded
    >[0];

  it("shows a barbell's lb plan to 5 lb, and a kept set as planned, not changed", () => {
    const plan = shown(row, undefined, bench, "us");
    expect(plan.load).toBe("220");
    const kept = recorded(set("100"), bench, "us", t);
    expect(kept.load).toBe("220");
    expect(differs(kept.load, plan.load, false)).toBe(false);
    // Without its target, as a resave reads it, the stored load stays exact.
    expect(recorded(set("100"), bench, "us").load).toBe("220.46");
  });

  it("leaves a kg plan's load as stored, to the hundredth", () => {
    const kg = { ...bench, unit: "kg" } as Exercise;
    const [kgRow] = blocks(live([target("k", { load_kg: "73.1417" })]), [], (id) => id)[0].rows as [
      Row,
    ];
    expect(shown(kgRow, undefined, kg, "metric").load).toBe("73.14");
  });
});

describe("live workout rows", () => {
  it("numbers working sets after a warm-up, and ticks a planned set under a stable ID", () => {
    const idFor = (t: string) => `id-${t}`;
    const [block] = blocks(
      live([target("w", { set_type: "warm_up" }), target("a"), target("b")]),
      [],
      idFor,
    );
    expect(block.rows.map((r) => r.label)).toEqual(["W1", "1", "2"]);
    expect(block.rows.map((r) => r.id)).toEqual(["id-w", "id-a", "id-b"]);
  });

  it("never guesses a planned range, and sends an untouched planned load exactly", () => {
    const range = target("r", { reps_min: 4, reps_max: 6, load_kg: "0" });
    const [block] = blocks(live([range, target("a")]), [], (t) => t);
    const [rangeRow, exactRow] = block.rows as [Row, Row];
    const blank = { load: "", amount: "" };
    expect(
      setToSend(rangeRow, blank, shown(rangeRow, undefined, bench, "us"), bench, "us"),
    ).toEqual({ ask: "amount" });
    const sent = setToSend(exactRow, blank, shown(exactRow, rangeRow, bench, "us"), bench, "us");
    expect(sent).toMatchObject({
      body: { reps: 5, load: { value: "79.3786647500", unit: "kg" }, set_target_id: "a" },
    });
    const typed = setToSend(
      exactRow,
      { load: "180", amount: "4" },
      shown(exactRow, rangeRow, bench, "us"),
      bench,
      "us",
    );
    expect(typed).toMatchObject({ body: { reps: 4, load: { value: "180", unit: "lb" } } });
  });

  it("marks a value off the plan, and a range only outside it", () => {
    expect(differs("4", "5", false)).toBe(true);
    expect(differs("5", "5", false)).toBe(false);
    expect(differs("6", "4–6", true)).toBe(false);
    expect(differs("3", "4–6", true)).toBe(true);
    expect(differs("7", "4–6", true)).toBe(true);
    expect(differs("", "5", false)).toBe(false);
  });
});

describe("a ruck in a workout", () => {
  const ruck = {
    ...bench,
    id: "ruck",
    name: "Ruck",
    measured_by: "distance",
    seed_key: "ruck",
  } as Exercise;
  const row: Row = {
    id: "r1",
    exerciseId: "ruck",
    warmUp: false,
    nth: 1,
    label: "1",
    target: null,
    set: null,
    position: 400,
  };
  const none = { load: "", amount: "", range: false };

  it("sends minutes and a pack weight, with no distance", () => {
    const sent = setToSend(row, { load: "35", amount: "45" }, none, ruck, "us");
    expect(sent).toMatchObject({
      body: { duration_seconds: 2700, load: { value: "35", unit: "lb" } },
    });
    expect("body" in sent && sent.body.distance).toBeFalsy();
    // Just the minutes is enough; the weight is optional.
    expect(setToSend(row, { load: "", amount: "30" }, none, ruck, "us")).toMatchObject({
      body: { duration_seconds: 1800 },
    });
    expect(setToSend(row, { load: "35", amount: "" }, none, ruck, "us")).toEqual({
      ask: "amount",
    });
  });

  it("reads a ticked ruck as its pack weight and minutes", () => {
    const set = {
      load_kg: "15.87573295",
      reps: null,
      duration_seconds: 2700,
      distance_m: null,
    };
    expect(setText(recorded(set as never, ruck, "us"), ruck, "us")).toBe("35 lb × 45 min");
  });
});

describe("a farmer's carry in a workout", () => {
  const carry = {
    ...bench,
    id: "carry",
    name: "Farmer's carry",
    load_convention: "per_hand",
    measured_by: "distance",
    seed_key: "farmers_carry",
  } as Exercise;
  const planned: Row = {
    id: "c1",
    exerciseId: "carry",
    warmUp: false,
    nth: 1,
    label: "1",
    // 0.02 mi, planned with no load.
    target: target("t", { reps_min: null, reps_max: null, distance_m: "32.18688", load_kg: null }),
    set: null,
    position: 200,
  };

  it("sends a time and a weight per hand, keeping the planned distance", () => {
    const plan = shown(planned, undefined, carry, "us");
    expect(plan.amount).toBe("");
    expect(setToSend(planned, { load: "70", amount: "0:45" }, plan, carry, "us")).toMatchObject({
      body: {
        duration_seconds: 45,
        distance: { value: "32.18688", unit: "m" },
        load: { value: "70", unit: "lb" },
      },
    });
    // With nothing planned, a time and weight are enough.
    const added = { ...planned, target: null };
    const sent = setToSend(added, { load: "70", amount: "60" }, plan, carry, "us");
    expect(sent).toMatchObject({ body: { duration_seconds: 60 } });
    expect("body" in sent && sent.body.distance).toBeFalsy();
  });
});

describe("live workout text", () => {
  it("reads a set with its units and at most one decimal", () => {
    expect(setText({ load: "220.46", amount: "5" }, bench, "us")).toBe("220.5 lb × 5");
    expect(setText({ load: "BW", amount: "8" }, bench, "us")).toBe("BW × 8");
    const run = { ...bench, measured_by: "distance" } as Exercise;
    expect(setText({ load: "", amount: "5" }, run, "metric")).toBe("5 km");
  });
});

// Sets as the server returns them; 45 lb is 20.41 kg, 135 lb 61.23 kg.
const done = (id: string, set_type: "warm_up" | "working", load_kg: string, reps: number) =>
  ({
    id,
    exercise_id: "bench",
    set_type,
    reps,
    load_kg,
    duration_seconds: null,
    distance_m: null,
    effort: null,
    estimated_one_rep_max_kg: null,
    set_target_id: null,
  }) as LiveWorkout["session"]["sets"][number];

describe("warm-ups", () => {
  const lastTime = {
    exercise_id: "bench",
    local_date: "2026-12-03",
    sets: [
      done("l1", "warm_up", "20.41165665", 10),
      done("l2", "warm_up", "61.23496995", 5),
      done("l3", "working", "77.11070290", 5),
      done("l4", "working", "77.11070290", 4),
    ],
  };
  const withLast = (targets: SetTargetOut[], sets: LiveWorkout["session"]["sets"] = []) =>
    ({ ...live(targets, sets), last_time: [lastTime] }) as LiveWorkout;

  it("lists warm-ups first as W1, W2, whatever order they were ticked in", () => {
    // A warm-up added after the working sets, and one ticked as a warm-up.
    const [block] = blocks(
      withLast(
        [target("w", { set_type: "warm_up" }), target("a")],
        [done("x", "warm_up", "40", 5)],
      ),
      [{ id: "y", exerciseId: "bench" }],
      (t) => t,
      new Map([["y", "warm_up"]]),
    );
    expect(block.rows.map((r) => [r.id, r.label])).toEqual([
      ["w", "W1"],
      ["x", "W2"],
      ["y", "W3"],
      ["a", "1"],
    ]);
  });

  it("makes a planned working set a warm-up, and sends it as one", () => {
    const [block] = blocks(
      withLast([target("a"), target("b")]),
      [],
      (t) => t,
      new Map([["a", "warm_up"]]),
    );
    const [warm, work] = block.rows as [Row, Row];
    expect([warm.label, work.label]).toEqual(["W1", "1"]);
    const sent = setToSend(
      warm,
      { load: "", amount: "" },
      shown(warm, undefined, bench, "us"),
      bench,
      "us",
    );
    expect(sent).toMatchObject({ body: { set_type: "warm_up", set_target_id: "a" } });
  });

  it("compares each set with last time's of the same kind and number", () => {
    const [block] = blocks(
      withLast([
        target("w1", { set_type: "warm_up" }),
        target("w2", { set_type: "warm_up" }),
        target("a"),
        target("b"),
        target("c"),
      ]),
      [],
      (t) => t,
    );
    const texts = block.rows.map((r) => lastText(block.last, r, bench, "us"));
    // Last time had two working sets: working set 3 has no match, so it shows nothing.
    expect(texts).toEqual(["45 lb × 10", "135 lb × 5", "170 lb × 5", "170 lb × 4", "–"]);
  });

  it("never compares a set with last time's set of another kind or number", () => {
    // Today: three warm-ups (one added, one converted from a working set), two working sets.
    // Last time: two warm-ups, two working sets.
    const [block] = blocks(
      withLast([target("w1", { set_type: "warm_up" }), target("a"), target("b"), target("c")]),
      [{ id: "added", exerciseId: "bench" }],
      (t) => t,
      new Map([
        ["a", "warm_up"],
        ["added", "warm_up"],
      ]),
    );
    expect(block.rows.map((r) => r.label)).toEqual(["W1", "W2", "W3", "1", "2"]);
    const texts = block.rows.map((r) => lastText(block.last, r, bench, "us"));
    // W3 has no warm-up 3 last time: nothing, not last time's W2 or a working set.
    expect(texts).toEqual(["45 lb × 10", "135 lb × 5", "–", "170 lb × 5", "170 lb × 4"]);
    // Nor does it pre-fill W3's load from another set.
    const w3 = block.rows[2];
    expect(shown(w3, block.rows[1], bench, "us", block.last).load).not.toBe("135");
  });

  it("shows nothing for a warm-up when last time had no warm-ups", () => {
    const working = { ...lastTime, sets: lastTime.sets.filter((s) => s.set_type === "working") };
    const [block] = blocks(
      {
        ...live([target("w1", { set_type: "warm_up", load_kg: null }), target("a")]),
        last_time: [working],
      } as LiveWorkout,
      [],
      (t) => t,
    );
    const [w1, a] = block.rows as [Row, Row];
    expect(lastText(block.last, w1, bench, "us")).toBe("–");
    expect(shown(w1, undefined, bench, "us", block.last).load).toBe("");
    expect(lastText(block.last, a, bench, "us")).toBe("170 lb × 5");
  });

  it("pre-fills a warm-up's load the plan leaves out from last time's warm-up (#37)", () => {
    const [block] = blocks(
      withLast([
        target("w1", { set_type: "warm_up", load_kg: null }),
        target("w2", { set_type: "warm_up", load_kg: null }),
      ]),
      [],
      (t) => t,
    );
    const [w1, w2] = block.rows as [Row, Row];
    expect(shown(w1, undefined, bench, "us", block.last).load).toBe("45");
    expect(shown(w2, w1, bench, "us", block.last).load).toBe("135");
    // Without last time it stays empty: never guessed.
    expect(shown(w1, undefined, bench, "us").load).toBe("");
  });
});

describe("history grid", () => {
  it("lines up each session's warm-ups and working sets by number", () => {
    const older = { local_date: "2026-11-30", sets: [done("a", "working", "100", 5)] };
    const newer = {
      local_date: "2026-12-03",
      sets: [
        done("b", "warm_up", "60", 5),
        { ...done("o", "working", "50", 8), exercise_id: "row" },
        done("c", "working", "102.5", 5),
        done("d", "working", "102.5", 4),
      ],
    };
    const grid = historyGrid([older, newer], "bench");
    expect(grid.map((r) => [r.warmUp, r.nth, r.cells.map((c) => c?.id ?? null)])).toEqual([
      [true, 1, [null, "b"]],
      [false, 1, ["a", "c"]],
      [false, 2, [null, "d"]],
    ]);
  });
});

describe("removing from today's session", () => {
  it("renumbers what's left of each kind, and drops an exercise with nothing left", () => {
    const targets = [
      target("w1", { set_type: "warm_up" }),
      target("w2", { set_type: "warm_up" }),
      target("a"),
      target("b"),
      target("c"),
    ];
    // W1 and working set 2 removed; a set ticked as working set 3 stays.
    const [block] = blocks(
      live(
        targets,
        [done("c-set", "working", "80", 5)].map((x) => ({ ...x, set_target_id: "c" })),
      ),
      [],
      (t) => t,
      new Map(),
      new Set(["w1", "b"]),
    );
    expect(block.rows.map((r) => [r.id, r.label])).toEqual([
      ["w2", "W1"],
      ["a", "1"],
      ["c-set", "2"],
    ]);
    // A ticked planned set is never hidden by a skip: it stays until deleted.
    const kept = blocks(
      live(targets, [{ ...done("c-set", "working", "80", 5), set_target_id: "c" }]),
      [],
      (t) => t,
      new Map(),
      new Set(["c"]),
    );
    expect(kept[0].rows.map((r) => r.id)).toContain("c-set");
    const gone = blocks(live(targets), [], (t) => t, new Map(), new Set(targets.map((t) => t.id)));
    expect(gone).toEqual([]);
  });

  it("puts a deleted set back with exactly the values it had", () => {
    const set = { ...done("x", "warm_up", "61.23496995", 5), set_target_id: "w1", effort: 7 };
    expect(resend(set, 3)).toEqual({
      exercise_id: "bench",
      set_type: "warm_up",
      set_target_id: "w1",
      position: 3,
      reps: 5,
      duration_seconds: null,
      distance: null,
      load: { value: "61.23496995", unit: "kg" },
      effort: 7,
    });
  });
});
