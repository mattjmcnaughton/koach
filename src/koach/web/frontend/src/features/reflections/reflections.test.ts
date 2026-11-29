import type { Entry } from "@/features/log/measurements";
import { describe, expect, it } from "vitest";
import { type Reflection, reflectionEdit, reflectionRow } from "./reflections";

function entry(reflection: Partial<NonNullable<Entry["reflection"]>> | null): Entry {
  return {
    id: "00000000-0000-4000-8000-000000000001",
    kind: "reflection",
    local_date: "2026-11-25",
    local_time: "21:30:00",
    source: "person",
    agent_id: null,
    created_at: "2026-11-25T21:30:00Z",
    measurement: null,
    reflection:
      reflection === null
        ? null
        : {
            energy: null,
            mood: null,
            soreness: null,
            stress: null,
            sleep_quality: null,
            note: null,
            estimated: [],
            ...reflection,
          },
  };
}

describe("reflectionRow", () => {
  it("lists the ratings given, in order, with ≈ only on an estimated one", () => {
    const row = reflectionRow(
      entry({ sleep_quality: 2, energy: 4, stress: 5, mood: 3, estimated: ["mood"] }),
    );
    expect(row).toEqual({ title: "Reflection", detail: "Energy 4 · Mood ≈3 · Stress 5 · Sleep 2" });
  });

  it("says there is a note without showing it, and a dash with nothing", () => {
    expect(reflectionRow(entry({ note: "A long synthetic evening" }))?.detail).toBe("A note");
    expect(reflectionRow(entry({}))?.detail).toBe("—");
  });

  it("is not a row for any other entry", () => {
    expect(reflectionRow(entry(null))).toBeNull();
  });
});

describe("reflectionEdit", () => {
  const saved: Reflection = {
    energy: 4,
    mood: 3,
    soreness: null,
    stress: 2,
    sleep_quality: null,
    note: "Synthetic evening",
    estimated: ["mood"],
  };
  const ratings = { energy: 4, mood: 3, soreness: null, stress: 2, sleep_quality: null };

  it("sends nothing when nothing changed, so an estimate keeps its mark", () => {
    expect(reflectionEdit(saved, "21:30", ratings, "Synthetic evening", "21:30")).toEqual({});
  });

  it("sends a picked, a cleared and a new rating, and only those", () => {
    const body = reflectionEdit(
      saved,
      "21:30",
      { ...ratings, mood: 4, stress: null, soreness: 1 },
      "Synthetic evening",
      "21:30",
    );
    expect(body).toEqual({ mood: 4, stress: null, soreness: 1 });
  });

  it("leaves an untouched note with a trailing newline alone", () => {
    const untrimmed = { ...saved, note: "Long day.\n" };
    expect(reflectionEdit(untrimmed, "21:30", ratings, "Long day.\n", "21:30")).toEqual({});
  });

  it("clears an emptied note and time to unknown", () => {
    expect(reflectionEdit(saved, "21:30", ratings, "  ", "")).toEqual({
      note: null,
      local_time: null,
    });
  });
});
