import type { Entry } from "@/features/log/measurements";
import { describe, expect, it } from "vitest";
import { addDays, weekLabel, weekStart } from "./dates";
import { daySummary, shownDays } from "./log";
import { type PlanItem, dayMark, planOffers, plansByDate, weekSummary } from "./plans";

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

function plan(
  kind: PlanItem["kind"],
  local_date: string,
  outcome: PlanItem["outcome"] = null,
): PlanItem {
  n += 1;
  return {
    id: `00000000-0000-4000-9000-${String(n).padStart(12, "0")}`,
    kind,
    local_date,
    local_time: null,
    created_at: "2026-11-29T12:00:00Z",
    workout:
      kind === "rest"
        ? null
        : { name: "Strength A", activity_type: "strength", template_id: null, exercises: [] },
    outcome,
  };
}

function done(entry_id: string, entry_local_date: string): PlanItem["outcome"] {
  return {
    outcome: "done",
    reason: null,
    entry_id,
    entry_local_date,
    source: "person",
    agent_id: null,
    recorded_at: "2026-11-29T12:00:00Z",
  };
}

describe("shownDays", () => {
  const log = [
    entry("meal", "2026-11-17", "19:00"),
    entry("drink", "2026-11-17"),
    entry("meal", "2026-11-17", "08:00"),
    entry("measurement", "2026-11-19"),
    entry("drink", "2026-11-16"),
  ];

  it("lists newest day first and each day's entries by time, untimed last", () => {
    const days = shownDays(log, [], "all");
    expect(days.map((d) => d.date)).toEqual(["2026-11-19", "2026-11-17", "2026-11-16"]);
    expect(days[1].entries.map((e) => [e.kind, e.local_time])).toEqual([
      ["meal", "08:00"],
      ["meal", "19:00"],
      ["drink", null],
    ]);
  });

  it("keeps only the days with something the filter shows", () => {
    expect(shownDays(log, [], "drinks").map((d) => [d.date, d.entries.length])).toEqual([
      ["2026-11-17", 1],
      ["2026-11-16", 1],
    ]);
    expect(shownDays(log, [], "measurements").map((d) => d.date)).toEqual(["2026-11-19"]);
    expect(shownDays(log, [], "plans")).toEqual([]);
  });

  it("shows plan items under Everything and Plans, on days with nothing logged too", () => {
    const session = entry("training_session", "2026-11-18");
    // Done on Wednesday for Monday's plan; rest on a day with nothing logged.
    const monday = plan("workout", "2026-11-16", done(session.id, "2026-11-18"));
    const rest = plan("rest", "2026-11-20");
    const plans = [monday, rest];
    const all = shownDays([...log, session], plans, "all");
    // The session an outcome links shows through its plan item, not twice.
    expect(all.map((d) => [d.date, d.entries.length, d.plans.length])).toEqual([
      ["2026-11-20", 0, 1],
      ["2026-11-19", 1, 0],
      ["2026-11-17", 3, 0],
      ["2026-11-16", 1, 1],
    ]);
    expect(shownDays([...log, session], plans, "plans").map((d) => d.date)).toEqual([
      "2026-11-20",
      "2026-11-16",
    ]);
    // Training shows sessions, linked or not, and no plan items.
    const training = shownDays([...log, session], plans, "training");
    expect(training.map((d) => [d.date, d.entries.length, d.plans.length])).toEqual([
      ["2026-11-18", 1, 0],
    ]);
  });
});

describe("planOffers", () => {
  const day = "2026-11-24";
  const strength = { id: "s1", activity_type: "strength" };
  const run = { id: "r1", activity_type: "run" };

  it("offers unrecorded rest replaced by a workout no outcome links, and nothing else", () => {
    const rest = plan("rest", day);
    expect(planOffers(plansByDate([rest])(day), [run])).toEqual(new Map([[rest.id, "r1"]]));
    expect(planOffers(plansByDate([rest])(day), []).size).toBe(0);
    const recorded = plansByDate([{ ...rest, outcome: done("r1", day) }]);
    expect(planOffers(recorded(day), [run]).size).toBe(0);
    expect(planOffers(plansByDate([])(day), [run]).size).toBe(0);
  });

  it("offers each unrecorded planned workout a session of its type to mark done", () => {
    const a = plan("workout", day);
    const b = plan("workout", day);
    const rest = plan("rest", day);
    const recorded = { ...plan("workout", day), outcome: done("x", day) };
    const plans = plansByDate([a, b, rest, recorded])(day);
    // Two matches are a choice: both are offered, and rest is not.
    expect(planOffers(plans, [run, strength])).toEqual(
      new Map([
        [a.id, "s1"],
        [b.id, "s1"],
      ]),
    );
    // A session of another type matches no planned workout, so rest is offered.
    expect(planOffers(plans, [run])).toEqual(new Map([[rest.id, "r1"]]));
  });
});

describe("dayMark", () => {
  const day = "2026-11-24";
  const marked = (items: PlanItem[], recorded = 0) => dayMark(plansByDate(items)(day), recorded);
  const outcome = (kind: "done" | "partly_done" | "skipped" | "replaced") =>
    ({ ...done("x", day), outcome: kind }) as NonNullable<PlanItem["outcome"]>;

  it("is done once a workout is recorded, planned or not, even beside planned rest", () => {
    expect(marked([], 1)).toBe("done");
    expect(marked([plan("rest", day)], 1)).toBe("done");
    expect(marked([{ ...plan("workout", day), outcome: outcome("partly_done") }])).toBe("done");
  });

  it("is planned while a workout waits, and a skipped one doesn't count as done", () => {
    expect(marked([plan("workout", day), plan("rest", day)])).toBe("planned");
    expect(marked([{ ...plan("workout", day), outcome: outcome("skipped") }])).toBe(null);
    expect(
      marked([{ ...plan("workout", day), outcome: outcome("skipped") }, plan("rest", day)]),
    ).toBe("rest");
  });

  it("is rest for planned rest alone, and nothing for an empty day", () => {
    expect(marked([plan("rest", day)])).toBe("rest");
    expect(marked([])).toBe(null);
  });
});

describe("weekSummary", () => {
  it("counts sessions with their plural and what is planned to come", () => {
    expect(weekSummary(2, 4)).toBe("2 sessions recorded, 4 planned to come");
    expect(weekSummary(1, 0)).toBe("1 session recorded");
    expect(weekSummary(0, 1)).toBe("1 planned to come");
    expect(weekSummary(0, 0)).toBe("Nothing recorded or planned yet");
  });
});

describe("daySummary", () => {
  const e = (fields: Partial<Entry>) => ({ local_date: "2026-11-24", ...fields }) as Entry;
  const steps = e({
    kind: "measurement",
    measurement: { kind: "steps", value: "6200", estimated: [] },
  });
  const weight = e({
    kind: "measurement",
    measurement: { kind: "body_weight", value: "80", estimated: [] },
  });

  it("counts kinds with their plurals, steps by value, other measurements apart", () => {
    const meals = [e({ kind: "meal" }), e({ kind: "meal" })];
    expect(daySummary([e({ kind: "training_session" }), ...meals, steps, weight], [])).toBe(
      "1 workout · 2 meals · 6,200 steps · 1 measurement",
    );
  });

  it("counts plan items as planned, and says nothing for an empty day", () => {
    expect(daySummary([e({ kind: "drink" })], [plan("rest", "2026-11-24")])).toBe(
      "1 drink · 1 planned",
    );
    expect(daySummary([], [])).toBe("");
  });

  it("counts a planned workout done, whose session shows through it, as a workout", () => {
    const linked = plan("workout", "2026-11-24", done("s1", "2026-11-24"));
    expect(daySummary([], [linked, plan("workout", "2026-11-24")])).toBe("1 workout · 1 planned");
  });
});
