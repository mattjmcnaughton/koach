import { describe, expect, it } from "vitest";
import { type Entry, formatValue, todayIn } from "./measurements";

function entry(
  kind: "steps" | "sleep" | "body_weight",
  value: string | null,
  estimated: string[] = [],
): Entry {
  return {
    id: "00000000-0000-4000-8000-000000000001",
    kind: "measurement",
    local_date: "2026-11-29",
    local_time: null,
    source: "person",
    agent_id: null,
    created_at: "2026-11-29T12:00:00Z",
    measurement: { kind, value, estimated },
  };
}

describe("formatValue", () => {
  it("shows a stored kilogram value in lb for US units, rounded only for display", () => {
    // 310 lb stored exactly as 140.61363470 kg reads back as 310 lb.
    expect(formatValue(entry("body_weight", "140.61363470"), "us")).toBe("310 lb");
    expect(formatValue(entry("body_weight", "140.61363470"), "metric")).toBe("140.61 kg");
  });

  it("never shows an unknown value as zero", () => {
    expect(formatValue(entry("steps", null), "us")).toBe("—");
    expect(formatValue(entry("steps", "0"), "us")).toBe("0 steps");
  });

  it("marks an estimate", () => {
    expect(formatValue(entry("sleep", "7.5", ["value"]), "metric")).toBe("≈ 7.5 h");
    expect(formatValue(entry("steps", "8200"), "metric")).toBe("8,200 steps");
  });
});

describe("todayIn", () => {
  it("is the profile's date, not the device's or UTC's", () => {
    // 04:30 UTC on Monday is still 23:30 on Sunday in New York.
    const instant = new Date("2026-11-30T04:30:00Z");
    expect(todayIn("America/New_York", instant)).toBe("2026-11-29");
    expect(todayIn("Europe/London", instant)).toBe("2026-11-30");
  });
});
