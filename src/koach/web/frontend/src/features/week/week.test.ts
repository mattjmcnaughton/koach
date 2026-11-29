import type { Entry } from "@/features/log/measurements";
import { describe, expect, it } from "vitest";
import { addDays, weekLabel, weekStart } from "./dates";
import { shownDates } from "./log";

describe("weekStart", () => {
  it("is the Monday of the week, Sunday included in the week before it", () => {
    expect(weekStart("2026-11-29")).toBe("2026-11-23"); // Sunday
    expect(weekStart("2026-11-30")).toBe("2026-11-30"); // Monday
    expect(weekStart("2026-11-25")).toBe("2026-11-23");
  });

  it("crosses a month, a year and the US clock change on dates alone", () => {
    expect(weekStart("2027-01-01")).toBe("2026-12-28");
    // Clocks go back on Sun Nov 1 2026; a local-time sum would land on Saturday.
    expect(addDays("2026-10-26", 7)).toBe("2026-11-02");
    expect(addDays("2026-03-01", -1)).toBe("2026-02-28");
  });
});

describe("weekLabel", () => {
  it("names the month once inside a month and twice across one", () => {
    expect(weekLabel("2026-11-23")).toBe("Nov 23 – 29");
    expect(weekLabel("2026-11-30")).toBe("Nov 30 – Dec 6");
  });
});

let n = 0;
function entry(kind: Entry["kind"], local_date: string, local_time: string | null = null): Entry {
  n += 1;
  return {
    id: `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`,
    kind,
    local_date,
    local_time,
    source: "person",
    agent_id: null,
    created_at: `2026-11-29T12:00:${String(n).padStart(2, "0")}Z`,
    measurement: null,
  };
}

describe("shownDates", () => {
  const log = [
    entry("meal", "2026-11-17", "19:00"),
    entry("drink", "2026-11-17"),
    entry("meal", "2026-11-17", "08:00"),
    entry("measurement", "2026-11-19"),
    entry("drink", "2026-11-16"),
  ];

  it("lists newest day first and each day's entries by time, untimed last", () => {
    const days = shownDates(log, "all");
    expect(days.map(([date]) => date)).toEqual(["2026-11-19", "2026-11-17", "2026-11-16"]);
    const [, tuesday] = days[1];
    expect(tuesday.map((e) => [e.kind, e.local_time])).toEqual([
      ["meal", "08:00"],
      ["meal", "19:00"],
      ["drink", null],
    ]);
  });

  it("keeps only the days with something the filter shows", () => {
    expect(shownDates(log, "drinks").map(([date, es]) => [date, es.length])).toEqual([
      ["2026-11-17", 1],
      ["2026-11-16", 1],
    ]);
    expect(shownDates(log, "measurements").map(([date]) => date)).toEqual(["2026-11-19"]);
    // Plans shows plan items only, never entries.
    expect(shownDates(log, "plans")).toEqual([]);
  });
});
