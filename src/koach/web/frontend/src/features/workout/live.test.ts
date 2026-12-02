import type { SetTargetOut } from "@/features/training/templates";
import type { Exercise } from "@/features/training/training";
import { describe, expect, it } from "vitest";
import { type LiveWorkout, type Row, blocks, differs, setToSend, shown } from "./live";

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
