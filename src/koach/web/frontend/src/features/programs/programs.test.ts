import { describe, expect, it } from "vitest";
import { type Program, dayLabel, programMark, slotsByWeek, startConfirmation } from "./programs";

describe("a program's start confirmation (PROP-1, Q10 and Q11 defaults)", () => {
  // Started Wed 9 Dec 2026: Mon 7 Dec is before the start, Thu 17 Dec an off day.
  const preview = {
    program_id: "p",
    starts_on: "2026-12-09",
    lines: ["Thu 10 Dec · Lower A · week 1", "Mon 14 Dec · Upper A · week 2"],
    count: 2,
    basis: ["s2", "s3"],
    left_out: [
      {
        on_date: "2026-12-07",
        week: 1,
        template_name: "Upper A",
        reason: "before_start" as const,
      },
      { on_date: "2026-12-17", week: 2, template_name: "Lower A", reason: "off_day" as const },
    ],
  };

  it("lists what it plans, then each slot left out and why, counting only what it plans", () => {
    expect(startConfirmation(preview)).toEqual({
      lines: [
        "Thu 10 Dec · Lower A · week 1",
        "Mon 14 Dec · Upper A · week 2",
        "Mon 7 Dec · Upper A · week 1 · Not planned: before the start",
        "Thu 17 Dec · Lower A · week 2 · Not planned: off day",
      ],
      count: 2,
      basis: ["s2", "s3"],
    });
  });

  it("writes dates as the server does, whatever the month", () => {
    expect(dayLabel("2026-12-31")).toBe("Thu 31 Dec");
    expect(dayLabel("2027-01-04")).toBe("Mon 4 Jan");
  });
});

describe("programs on screen", () => {
  it("marks a workout a program planned with the program and week", () => {
    const program = { program_run_id: "r", program_id: "p", name: "Strength block", week: 4 };
    expect(programMark({ program })).toBe("Strength block · week 4");
    expect(programMark({ program: null })).toBeNull();
  });

  it("lists each week's slots in weekday order, an empty week as none", () => {
    const slot = (week: number, weekday: number, name: string) => ({
      id: `${week}${weekday}`,
      week,
      weekday,
      position: 0,
      template_id: name,
      template_name: name,
      template_removed: false,
    });
    const program: Program = {
      id: "p",
      name: "Block",
      system_id: null,
      weeks: 2,
      created_at: "2026-11-29T00:00:00Z",
      slots: [slot(1, 4, "Lower A"), slot(1, 1, "Upper A")],
    };
    expect(slotsByWeek(program)).toEqual([
      { week: 1, slots: ["Mon · Upper A", "Thu · Lower A"] },
      { week: 2, slots: [] },
    ]);
  });
});
