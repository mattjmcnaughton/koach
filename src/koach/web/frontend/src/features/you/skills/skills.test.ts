import { describe, expect, it } from "vitest";
import { SKILL_INSTRUCTIONS_MAX, draftProblem, skillsSummary } from "./skills";

const ok = { name: "Deload week", when_to_use: "When I say deload", instructions: "" };

describe("draftProblem", () => {
  it("accepts a name and when-to-use at their limits, as the server strips them", () => {
    expect(
      draftProblem({ ...ok, name: ` ${"n".repeat(60)} `, when_to_use: "w".repeat(300) }),
    ).toBeNull();
  });

  it("refuses one character past each limit", () => {
    expect(draftProblem({ ...ok, name: "n".repeat(61) })).toBe("Keep the name to 60 characters.");
    expect(draftProblem({ ...ok, when_to_use: "w".repeat(301) })).toBe(
      "Keep “When to use” to 300 characters.",
    );
    expect(draftProblem({ ...ok, instructions: "i".repeat(SKILL_INSTRUCTIONS_MAX + 1) })).toBe(
      "Keep the instructions to 20,000 characters.",
    );
  });

  it("needs a name and a when-to-use, but not instructions", () => {
    expect(draftProblem({ ...ok, name: "   " })).toBe("Give the skill a name.");
    expect(draftProblem({ ...ok, when_to_use: "" })).toBe("Say when the agent should use it.");
    expect(draftProblem(ok)).toBeNull();
  });
});

describe("skillsSummary", () => {
  const skill = (enabled: boolean) => ({
    id: crypto.randomUUID(),
    name: "x",
    when_to_use: "y",
    enabled,
    revision: 0,
    created_at: "2026-11-29T12:00:00Z",
  });

  it("counts skills and says how many are off", () => {
    expect(skillsSummary([])).toBe("None yet");
    expect(skillsSummary([skill(true)])).toBe("1 skill");
    expect(skillsSummary([skill(true), skill(false), skill(true)])).toBe("3 skills, 1 off");
  });
});
