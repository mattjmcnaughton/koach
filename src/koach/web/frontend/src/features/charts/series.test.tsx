import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Chart } from "./Chart";
import { type Series, runs, shown, summary, valueText } from "./series";

function series(overrides: Partial<Series>): Series {
  return {
    kind: "goal",
    start: "2026-11-29",
    end: "2026-12-05",
    today: "2026-12-05",
    period: "day",
    unit: "kg",
    title: "Squat 140 kg × 5",
    points: [],
    goal_id: "g",
    goal_kind: "reach",
    threshold: "140",
    threshold_high: null,
    direction: "at_least",
    habit_id: null,
    habit_period: null,
    streak: null,
    ...overrides,
  };
}

const point = (on: string, value: string, extra = {}) => ({
  on,
  value,
  estimated: false,
  incomplete: false,
  target: null,
  reached: null,
  ...extra,
});

describe("chart series", () => {
  it("shows kg in lb and a pace per mile for US units", () => {
    expect(valueText(series({}), shown(series({}), "111.13", "us"), "us")).toBe("245 lb");
    const pace = series({ unit: "s_per_km" });
    // 294.8 s/km is 7:54 per mile.
    expect(valueText(pace, shown(pace, "294.8", "us"), "us")).toBe("7:54/mi");
    expect(valueText(pace, shown(pace, "294.8", "metric"), "metric")).toBe("4:55/km");
  });

  it("breaks a line at a day with no reading, never bridging it", () => {
    const found = runs([
      point("2026-11-30", "100"),
      point("2026-12-01", "105"),
      point("2026-12-03", "110"),
    ]);
    expect(found.map((r) => r.map((p) => p.on))).toEqual([
      ["2026-11-30", "2026-12-01"],
      ["2026-12-03"],
    ]);
  });

  it("summarises the best and latest, and an empty series by its start", () => {
    const squat = series({
      points: [point("2026-11-30", "100"), point("2026-12-01", "105"), point("2026-12-03", "102")],
    });
    expect(summary(squat, "metric")).toBe(
      "Squat 140 kg × 5: best 105 kg on Dec 1, latest 102 kg on Dec 3, from Nov 29. Goal 140 kg.",
    );
    // A state goal has no best: only where it stands.
    const weight = series({
      title: "Body weight 170 to 176 lb",
      goal_kind: "keep",
      threshold: "77.1107029",
      threshold_high: "79.83225712",
      direction: "between",
      points: [point("2026-11-30", "80.83"), point("2026-12-01", "78.88")],
    });
    expect(summary(weight, "us")).toBe(
      "Body weight 170 to 176 lb: latest 173.9 lb on Dec 1, from Nov 29. Goal 170 lb to 176 lb.",
    );
    // A best time is better lower.
    const tenK = series({ title: "10K", unit: "s_per_km", threshold: "300", direction: "at_most" });
    expect(summary(tenK, "us")).toBe("10K: no readings since Nov 29. Goal 8:03/mi.");
  });

  it("draws an empty series as text, never a zero line", () => {
    render(<Chart series={series({})} units="metric" />);
    expect(screen.getByText("No readings since Nov 29")).toBeInTheDocument();
    expect(document.querySelectorAll("[data-testid=point]")).toHaveLength(0);
  });

  it("draws a habit week at 2 of 3 as a bar with its target, and its streak", () => {
    const habit = series({
      kind: "habit",
      period: "week",
      unit: "count",
      title: "Lift ≥ 3/week",
      threshold: null,
      direction: null,
      habit_period: "week",
      streak: 0,
      points: [point("2026-11-30", "2", { target: "3", reached: false })],
    });
    render(<Chart series={habit} units="metric" />);
    expect(document.querySelectorAll("[data-testid=bar]")).toHaveLength(1);
    expect(document.querySelectorAll("[data-testid=target]")).toHaveLength(1);
    expect(screen.getByText("Streak · 0 weeks")).toBeInTheDocument();
    expect(screen.getByText(/2 of 3 the week of Nov 30\. Streak: 0 weeks\./)).toBeInTheDocument();
  });
});

describe("habit bars", () => {
  it("draw a week over an at-most limit as short, whatever its height", () => {
    const limit = {
      kind: "habit" as const,
      start: "2026-11-23",
      end: "2026-12-05",
      today: "2026-12-05",
      period: "week" as const,
      unit: "portions",
      title: "Dessert ≤ 3/week",
      goal_id: null,
      goal_kind: null,
      threshold: null,
      threshold_high: null,
      direction: null,
      habit_id: "h",
      habit_period: "week" as const,
      streak: 0,
      points: [
        point("2026-11-23", "1", { target: "3", reached: true }),
        point("2026-11-30", "5", { target: "3", reached: false }),
      ],
    };
    const { container } = render(<Chart series={limit} units="metric" />);
    const fills = [...container.querySelectorAll("[data-testid=bar]")].map((b) =>
      b.getAttribute("fill"),
    );
    expect(fills).toEqual(["var(--color-chart)", "var(--color-sage-soft)"]);
  });
});
