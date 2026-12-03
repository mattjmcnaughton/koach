import { describe, expect, it } from "vitest";
import { judged, splitPaces, typedSplits, wholeSplits } from "./splits";

const MILE = 1609.344;
// 8:45–9:15/mi, stored per km as the API stores it.
const range = {
  pace_min_s_per_km: ((525 * 1000) / MILE).toFixed(6),
  pace_max_s_per_km: ((555 * 1000) / MILE).toFixed(6),
} as Parameters<typeof splitPaces>[1];

describe("mile splits", () => {
  it("counts whole miles in a planned distance, never rounding up", () => {
    expect(wholeSplits(5 * MILE)).toBe(5);
    expect(wholeSplits(5000)).toBe(3);
    expect(wholeSplits(null)).toBe(0);
  });

  it("judges every split but a shorter last one", () => {
    const splits = [{ distance_m: MILE }, { distance_m: MILE }, { distance_m: 321.8688 }];
    expect(splits.map((_, i) => judged(splits, i))).toEqual([true, true, false]);
    expect(judged([{ distance_m: 321.8688 }], 0)).toBe(true);
  });

  it("marks a slow mile off pace, but not the slow 0.2 mi left over", () => {
    const paces = splitPaces(
      [
        { duration_seconds: 540, distance_m: MILE },
        { duration_seconds: 560, distance_m: MILE },
        { duration_seconds: 120, distance_m: 321.8688 },
      ],
      range,
    );
    expect(paces.map((p) => p.off)).toEqual([false, true, false]);
    // Exactly at the slow limit is on pace.
    expect(splitPaces([{ duration_seconds: 555, distance_m: MILE }], range)[0].off).toBe(false);
    // A faster mile is no miss, and a mile without a time has no pace.
    const fast = splitPaces(
      [
        { duration_seconds: 480, distance_m: MILE },
        { duration_seconds: null, distance_m: MILE },
      ],
      range,
    );
    expect(fast).toEqual([
      { pace: (480 * 1000) / MILE, off: false },
      { pace: null, off: false },
    ]);
  });

  it("sends splits up to the last time, a blank distance as one mile, and refuses a gap", () => {
    expect(typedSplits([480, 475, 96, null], ["", "", "0.2", ""])).toEqual({
      splits: [
        { duration_seconds: 480, distance: { value: "1", unit: "mi" } },
        { duration_seconds: 475, distance: { value: "1", unit: "mi" } },
        { duration_seconds: 96, distance: { value: "0.2", unit: "mi" } },
      ],
      bad: -1,
    });
    expect(typedSplits([480, null, 470], ["", "", ""]).bad).toBe(1);
    expect(typedSplits([480], ["x"]).bad).toBe(0);
    expect(typedSplits([null, null], ["", ""])).toEqual({ splits: [], bad: -1 });
  });
});
