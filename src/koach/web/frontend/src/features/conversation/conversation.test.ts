import { describe, expect, it } from "vitest";
import { type ToolCall, dayLabel, joinWords, localParts, replyTo, viewCalls } from "./conversation";

const call = (position: number, tool: string, extra: Partial<ToolCall> = {}): ToolCall => ({
  position,
  tool,
  status: "done",
  entry_id: null,
  skill_id: null,
  ...extra,
});

describe("viewCalls", () => {
  it("puts every read on one line and keeps writes as rows in the order made", () => {
    const { reads, rows } = viewCalls([
      call(2, "record_entry", { entry_id: "e2" }),
      call(0, "read_profile"),
      call(1, "record_entry", { entry_id: "e1" }),
      call(3, "read_current_season"),
      call(4, "set_habit_target"),
    ]);
    expect(reads).toEqual(["your profile", "the current season"]);
    expect(rows.map((r) => (r.kind === "entry" ? r.call.entry_id : r.kind))).toEqual([
      "e1",
      "e2",
      "change",
    ]);
    expect(rows[2]).toMatchObject({ sentence: "Changed a habit target" });
  });

  it("shows a refused write as refused, never as recorded, and drops a failed read", () => {
    const { reads, rows } = viewCalls([
      call(0, "read_profile", { status: "failed" }),
      call(1, "record_entry", { status: "failed" }),
    ]);
    expect(reads).toEqual([]);
    expect(rows).toEqual([expect.objectContaining({ kind: "refused" })]);
  });

  it("names a read twice only once, and names an unknown read from its tool", () => {
    const { reads } = viewCalls([
      call(0, "list_entries"),
      call(1, "list_entries"),
      call(2, "read_plan_items"),
    ]);
    expect(reads).toEqual(["your log", "plan items"]);
  });
});

describe("an agent's edits and deletes", () => {
  it("reads an edit as Changed, a record as Recorded, and a delete as Deleted", () => {
    const { rows } = viewCalls([
      call(0, "record_entry", { entry_id: "e1" }),
      call(1, "edit_measurement", { entry_id: "e2" }),
      call(2, "edit_meal", { entry_id: "e3" }),
      call(3, "delete_entry"),
      call(4, "delete_usual_meal"),
    ]);
    expect(rows.map((row) => (row.kind === "entry" ? row.verb : row.sentence))).toEqual([
      "Recorded",
      "Changed",
      "Changed",
      "Deleted an entry",
      "Removed a usual meal",
    ]);
  });
});

describe("loaded skills", () => {
  it("gives each loaded skill its own line by ID, once, and drops a refused load", () => {
    const { reads, skills } = viewCalls([
      call(0, "list_skills"),
      call(1, "load_skill", { skill_id: "s1" }),
      call(2, "load_skill", { skill_id: "s1" }),
      call(3, "load_skill", { skill_id: "s2", status: "failed" }),
    ]);
    expect(reads).toEqual(["your skills"]);
    expect(skills).toEqual(["s1"]);
  });
});

describe("joinWords", () => {
  it.each([
    [[], ""],
    [["your log"], "your log"],
    [["a", "b"], "a and b"],
    [["a", "b", "c"], "a, b and c"],
  ])("%j reads %j", (words, text) => expect(joinWords(words)).toBe(text));
});

describe("dates", () => {
  it("dates a Turn in the profile's zone, not UTC", () => {
    // 03:30 UTC on the 30th is still the 29th in New York.
    expect(localParts("2026-11-30T03:30:00Z", "America/New_York")).toEqual({
      date: "2026-11-29",
      time: "22:30",
    });
  });

  it.each([
    ["2026-11-29", "Today"],
    ["2026-11-28", "Yesterday"],
    ["2026-11-23", "Mon, Nov 23"],
  ])("%s reads %s on Nov 29", (date, label) => expect(dayLabel(date, "2026-11-29")).toBe(label));

  it("crosses a month boundary for Yesterday", () => {
    expect(dayLabel("2026-11-30", "2026-12-01")).toBe("Yesterday");
  });
});

describe("replyTo", () => {
  it("is the newest reply, so a resend after a failure decides the outcome", () => {
    const turn = (id: string, status: "done" | "failed", reply_to: string | null) => ({
      id,
      status,
      reply_to,
      author: "agent" as const,
      agent_id: "koach",
      agent_name: "Koach",
      text: null,
      photo_sent: false,
      started_at: "2026-11-29T12:00:00Z",
      tool_calls: [],
    });
    const turns = [turn("a1", "failed", "p1"), turn("x", "done", "p0"), turn("a2", "done", "p1")];
    expect(replyTo(turns, "p1")?.id).toBe("a2");
    expect(replyTo(turns, "p9")).toBeUndefined();
  });
});
