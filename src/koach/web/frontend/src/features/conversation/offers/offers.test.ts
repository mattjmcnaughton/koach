import { describe, expect, it } from "vitest";
import {
  addDrafted,
  appliedOn,
  applyLabel,
  countLine,
  counted,
  draftedPreview,
  offerTitle,
  refusedWhy,
  shownLines,
} from "./offers";

const lines = (n: number) =>
  Array.from({ length: n }, (_, i) => ({
    position: i + 1,
    line: `Line ${i + 1}`,
    noun: "workout",
    tool: "plan_workout",
  }));

describe("countLine", () => {
  it("counts each noun in the order first drafted", () => {
    expect(
      countLine([
        { noun: "workout", count: 6 },
        { noun: "habit target", count: 1 },
      ]),
    ).toBe("6 workouts · 1 habit target");
  });

  it("makes a consonant y plural as -ies, and a vowel y as -s", () => {
    expect(counted(2, "entry")).toBe("2 entries");
    expect(counted(5, "rest day")).toBe("5 rest days");
    expect(counted(1, "entry")).toBe("1 entry");
    // The nouns of R2's newer writes (off days, training maxes, calorie targets).
    expect(counted(2, "training max")).toBe("2 training maxes");
    expect(counted(3, "off day")).toBe("3 off days");
    expect(counted(2, "calorie target")).toBe("2 calorie targets");
  });
});

describe("shownLines", () => {
  it("shows every line of an open offer with exactly 8, and no Show all", () => {
    expect(shownLines({ status: "open", lines: lines(8) }, false)).toEqual({
      lines: lines(8),
      more: false,
    });
  });

  it("shows 8 of 9 open lines with Show all, and all 9 once expanded", () => {
    const nine = lines(9);
    const folded = shownLines({ status: "open", lines: nine }, false);
    expect(folded.lines.map((l) => l.position)).toEqual([1, 2, 3, 4, 5, 6, 7, 8]);
    expect(folded.more).toBe(true);
    expect(shownLines({ status: "open", lines: nine }, true).lines).toHaveLength(9);
  });

  it("keeps a settled summary's lines behind Show all, however few", () => {
    expect(shownLines({ status: "applied", lines: lines(2) }, false)).toEqual({
      lines: [],
      more: true,
    });
    expect(shownLines({ status: "applied", lines: lines(2) }, true).lines).toHaveLength(2);
  });
});

describe("offerTitle", () => {
  it("names the agent when the offer has no title", () => {
    expect(offerTitle({ title: null }, "Koach")).toBe("Changes from Koach");
    expect(offerTitle({ title: "Deload week" }, "Koach")).toBe("Deload week");
  });
});

describe("addDrafted", () => {
  it("adds a later call's lines to the same offer's, and starts over for another offer", () => {
    const first = addDrafted(null, { offer_id: "o1", lines: [{ position: 1, line: "A" }] });
    const second = addDrafted(first, { offer_id: "o1", lines: [{ position: 2, line: "B" }] });
    expect(second.lines.map((l) => l.line)).toEqual(["A", "B"]);
    const other = addDrafted(second, { offer_id: "o2", lines: [{ position: 1, line: "C" }] });
    expect(other).toEqual({ offerId: "o2", lines: [{ position: 1, line: "C" }] });
  });
});

describe("refusedWhy", () => {
  it("says a recorded plan is why, and has a sentence for a code it doesn't know", () => {
    expect(refusedWhy("offer_touches_recorded_outcome")).toBe(
      "It has an outcome now, and recorded plans are never changed.",
    );
    expect(refusedWhy("something_new")).toBe("Koach couldn't make that change now.");
  });
});

describe("appliedOn", () => {
  it("reads the day in the person's time zone, not UTC's", () => {
    // 02:30 UTC on Nov 29 is still Nov 28 in New York.
    expect(appliedOn("2026-11-29T02:30:00Z", "America/New_York")).toBe("Nov 28");
    expect(appliedOn("2026-11-29T02:30:00Z", "UTC")).toBe("Nov 29");
  });
});

describe("draftedPreview", () => {
  const nine = Array.from({ length: 9 }, (_, i) => `- line ${i + 1}`).join("\n");

  it("shows 8 lines of 9 until Show all", () => {
    const shown = draftedPreview(nine, false);
    expect(shown.text.split("\n")).toHaveLength(8);
    expect(shown.text.endsWith("- line 8")).toBe(true);
    expect(shown.total).toBe(9);
    expect(draftedPreview(nine, true).text).toBe(nine);
  });

  it("shows exactly 8 lines whole, ignoring a trailing newline", () => {
    const eight = `${nine.split("\n").slice(0, 8).join("\n")}\n`;
    expect(draftedPreview(eight, false)).toEqual({ text: eight.trimEnd(), total: 8 });
  });

  it("counts no lines in empty text", () => {
    expect(draftedPreview("", false)).toEqual({ text: "", total: 0 });
  });
});

describe("applyLabel", () => {
  const line = (tool: string, noun: string) => ({ position: 1, line: "x", tool, noun });
  it("names a one-change offer's change by its tool's verb and noun", () => {
    expect(applyLabel({ lines: [line("plan_rest", "rest day")] })).toBe("Add rest day");
    expect(applyLabel({ lines: [line("remove_plan_item", "plan item")] })).toBe("Remove plan item");
    expect(applyLabel({ lines: [line("edit_instructions", "Instructions change")] })).toBe(
      "Save Instructions",
    );
    // The write ends a goal rather than removing it, and the noun "deletion" reads badly.
    expect(applyLabel({ lines: [line("remove_goal", "goal")] })).toBe("End goal");
    expect(applyLabel({ lines: [line("delete_entry", "deletion")] })).toBe("Delete entry");
  });
  it("reads Apply for a summary, an unknown verb or a drafting line", () => {
    expect(
      applyLabel({ lines: [line("plan_rest", "rest day"), line("plan_rest", "rest day")] }),
    ).toBe("Apply");
    expect(applyLabel({ lines: [line("answer_check_in", "check-in")] })).toBe("Apply");
    expect(applyLabel({ lines: [line("", "")] })).toBe("Apply");
  });
});
