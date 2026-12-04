import { describe, expect, it } from "vitest";
import {
  type ToolCall,
  ago,
  answers,
  asksQuestion,
  chartsOf,
  dayLabel,
  joinWords,
  localParts,
  previewLine,
  replyTo,
  showsMic,
  toolStep,
  viewCalls,
} from "./conversation";

const call = (position: number, tool: string, extra: Partial<ToolCall> = {}): ToolCall => ({
  position,
  tool,
  status: "done",
  entry_id: null,
  skill_id: null,
  ...extra,
});

describe("previewLine", () => {
  it("shows Koach's Markdown as its words, and an outside agent's text as written", () => {
    const text = "Your **squat** is [up](https://example.com):\n- 105 kg\n| a | b |\n| --- | --- |";
    const koach = {
      author: "agent" as const,
      agent_id: "koach",
      agent_name: "Koach",
      photo_count: 0,
    };
    expect(previewLine({ ...koach, text })).toBe("Koach: Your squat is up: 105 kg a b");
    // An outside agent may call itself Koach; its words are still plain.
    const other = { ...koach, agent_id: "0f6b2c1e-5d1a-4c1b-9f1e-1b2c3d4e5f60" };
    expect(previewLine({ ...other, text: "**hi**" })).toBe("Koach: **hi**");
  });
});

describe("viewCalls", () => {
  it("draws a shown chart as a card under the words, never as a row; a failed one draws nothing", () => {
    const chart = { title: "Squat" } as NonNullable<ToolCall["chart"]>;
    const calls = [
      call(2, "show_chart", { chart: { ...chart, title: "Bench" } }),
      call(0, "show_chart", { chart }),
      call(1, "show_chart", { status: "failed", chart: null }),
      // A chart only on show_chart's own call.
      call(3, "read_series", { chart }),
    ];
    expect(viewCalls(calls)).toEqual({ reads: ["series"], skills: [], rows: [] });
    expect(chartsOf(calls).map((c) => [c.position, c.chart.title])).toEqual([
      [0, "Squat"],
      [2, "Bench"],
    ]);
    expect(toolStep("show_chart")).toBe("Drawing a chart…");
  });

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

  it("gives writes drafted into an offer no row, done or refused: the card shows them", () => {
    const { rows } = viewCalls([
      call(0, "plan_rest", { offer_id: "o1" }),
      call(1, "record_entry", { offer_id: "o1", entry_id: null }),
      call(2, "plan_rest", { offer_id: "o1", status: "failed" }),
    ]);
    expect(rows).toEqual([]);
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
    expect(
      rows.map((row) =>
        row.kind === "entry" ? row.verb : "sentence" in row ? row.sentence : row.kind,
      ),
    ).toEqual(["Recorded", "Changed", "Changed", "Deleted an entry", "Removed a usual meal"]);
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

describe("clarifying questions", () => {
  const ask = {
    position: 1,
    tool: "ask_clarifying_question",
    status: "done" as const,
    entry_id: null,
    question: "About a cup of rice, or more?",
    options: ["About a cup", "Two cups"],
  };
  const read = { position: 0, tool: "read_usual_meals", status: "done" as const, entry_id: null };

  it("shows a question as a question, never as a change row", () => {
    const { reads, rows } = viewCalls([ask, read]);
    expect(reads).toEqual(["your usual meals"]);
    expect(rows).toEqual([
      { kind: "question", call: ask, question: ask.question, options: ask.options },
    ]);
  });

  it("asks only when the question is the reply's last call", () => {
    expect(asksQuestion([read, ask])).toBe(true);
    const after = { ...read, position: 2 };
    expect(asksQuestion([ask, after])).toBe(false);
    expect(asksQuestion([])).toBe(false);
  });

  it("reads each answer from the person's next Turn, and leaves the newest open", () => {
    const base = {
      agent_id: null,
      agent_name: null,
      reply_to: null,
      photo_count: 0,
      kind: "reply" as const,
      status: "done" as const,
      started_at: "2026-11-29T12:00:00Z",
    };
    const person = (id: string, text: string | null) => ({
      ...base,
      id,
      author: "person" as const,
      text,
      tool_calls: [],
    });
    const agent = (id: string) => ({
      ...base,
      id,
      author: "agent" as const,
      agent_id: "koach",
      text: "",
      tool_calls: [ask],
    });
    const turns = [person("p1", "lunch"), agent("a1"), person("p2", "Two cups"), agent("a2")];
    expect([...answers(turns)]).toEqual([["a1", "Two cups"]]);
    expect([...answers([agent("a1"), person("p2", null)])]).toEqual([["a1", "a photo"]]);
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
      time: "10:30 pm",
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
      photo_count: 0,
      kind: "reply" as const,
      started_at: "2026-11-29T12:00:00Z",
      tool_calls: [],
    });
    const turns = [turn("a1", "failed", "p1"), turn("x", "done", "p0"), turn("a2", "done", "p1")];
    expect(replyTo(turns, "p1")?.id).toBe("a2");
    expect(replyTo(turns, "p9")).toBeUndefined();
  });
});

describe("the mic", () => {
  const IPHONE =
    "Mozilla/5.0 (iPhone; CPU iPhone OS 19_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/19.1 Mobile/15E148 Safari/604.1";
  const IPAD_AS_MAC =
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/19.1 Safari/605.1.15";
  const CHROME_MAC =
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0 Safari/537.36";

  it("never shows on iPhone or iPad, even where the browser says it can dictate", () => {
    expect(showsMic(IPHONE, 5, true)).toBe(false);
    expect(showsMic(IPAD_AS_MAC, 5, true)).toBe(false);
  });

  it("shows on a desktop browser only when it can dictate", () => {
    expect(showsMic(CHROME_MAC, 0, true)).toBe(true);
    expect(showsMic(CHROME_MAC, 0, false)).toBe(false);
  });
});

describe("live steps and ages", () => {
  it("names a read as what it checks, and a write as what it does", () => {
    expect(toolStep("read_current_season")).toBe("Checking the current season…");
    expect(toolStep("add_goal")).toBe("Added a goal…");
    expect(toolStep("record_session_from_plan")).toBe("Working on your plan…");
  });

  it("says a last message's age in minutes, hours, then days", () => {
    const now = new Date("2026-12-02T21:00:00Z");
    expect(ago("2026-12-02T20:20:00Z", now)).toBe("40 min ago");
    expect(ago("2026-12-02T16:00:00Z", now)).toBe("5 h ago");
    expect(ago("2026-12-01T20:00:00Z", now)).toBe("yesterday");
  });
});
