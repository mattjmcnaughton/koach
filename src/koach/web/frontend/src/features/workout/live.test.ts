import type { SetTargetOut } from "@/features/training/templates";
import type { Exercise } from "@/features/training/training";
import { describe, expect, it } from "vitest";
import {
  type Item,
  type LiveWorkout,
  type Row,
  blocks,
  differs,
  groups,
  prescription,
  recorded,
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
    expect(block.rows.map((r) => r.label)).toEqual(["W", "1", "2"]);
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

describe("live workout text", () => {
  const items = (targets: SetTargetOut[]): Item[] => {
    const [block] = blocks(live(targets), [], (t) => t);
    return block.rows.map((row, i) => ({ row, before: block.rows[i - 1], block }));
  };

  it("reads a set with its units and at most one decimal", () => {
    expect(setText({ load: "220.46", amount: "5" }, bench, "us")).toBe("220.5 lb × 5");
    expect(setText({ load: "BW", amount: "8" }, bench, "us")).toBe("BW × 8");
    const run = { ...bench, measured_by: "distance" } as Exercise;
    expect(setText({ load: "", amount: "5" }, run, "metric")).toBe("5 km");
  });

  it("counts working sets only, with the first working set's figures", () => {
    // A 20 kg warm-up of 10 leads three working sets of 5 at 175 lb.
    const warm = target("w", { set_type: "warm_up", reps_min: 10, reps_max: 10, load_kg: "20" });
    const rows = items([warm, target("a"), target("b"), target("c")]);
    expect(prescription(rows, bench, "us")).toBe("3 × 5 at 175 lb");
  });

  it("groups consecutive rows of one exercise", () => {
    const rows = items([target("a"), target("b")]);
    const other = { ...rows[0], row: { ...rows[0].row, exerciseId: "row", id: "x" } };
    expect(groups([...rows, other]).map((g) => g.length)).toEqual([2, 1]);
  });
});
