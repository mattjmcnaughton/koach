import { afterEach, describe, expect, it, vi } from "vitest";
import { type Rule, ruleFor, writeRule } from "./rules";

const rule = (id: string, scope: Partial<Rule["scope"]>, text: string): Rule => ({
  id,
  text,
  created_at: "2026-11-29T12:00:00Z",
  scope: {
    kind: "activity_type",
    activity_type: null,
    system_id: null,
    workout_exercise_id: null,
    template_id: null,
    exercise_id: null,
    ...scope,
  },
});

const strength = rule("r-strength", { activity_type: "strength" }, "Add 5 lb");
const system = rule("r-system", { kind: "system", system_id: "s-1" }, "Add 5 lb a week");
const bench = rule(
  "r-bench",
  { kind: "template_exercise", workout_exercise_id: "we-1" },
  "Add 2.5 kg when all sets hit 5",
);
const rules = [strength, system, bench];

function stubFetch() {
  const fetch = vi.fn(async () => new Response(null, { status: 204 }));
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

const sent = (fetch: ReturnType<typeof stubFetch>) =>
  fetch.mock.calls.map((call) => {
    const [url, init] = call as unknown as [string, RequestInit];
    return { method: init.method, url, body: init.body ? JSON.parse(String(init.body)) : null };
  });

afterEach(() => vi.unstubAllGlobals());

describe("ruleFor", () => {
  it("finds only the rule on exactly that scope", () => {
    expect(ruleFor(rules, { system_id: "s-1" })).toBe(system);
    expect(ruleFor(rules, { workout_exercise_id: "we-1" })).toBe(bench);
    expect(ruleFor(rules, { activity_type: "strength" })).toBe(strength);
    // A system or exercise without its own rule has none, not the activity's.
    expect(ruleFor(rules, { system_id: "s-2" })).toBeUndefined();
    expect(ruleFor(rules, { activity_type: "run" })).toBeUndefined();
  });
});

describe("writeRule", () => {
  it("sets a new rule with the sheet's ID, trimmed", async () => {
    const fetch = stubFetch();
    await writeRule(undefined, { system_id: "s-2" }, "  Hold bench twice  ", "new-id");
    expect(sent(fetch)).toEqual([
      {
        method: "PUT",
        url: "/api/progression-rules",
        body: { id: "new-id", scope: { system_id: "s-2" }, text: "Hold bench twice" },
      },
    ]);
  });

  it("replaces the words keeping the rule's own ID", async () => {
    const fetch = stubFetch();
    await writeRule(system, { system_id: "s-1" }, "Add 10 lb a week", "new-id");
    expect(sent(fetch)[0].body).toEqual({
      id: "r-system",
      scope: { system_id: "s-1" },
      text: "Add 10 lb a week",
    });
  });

  it("removes the rule when the words are cleared", async () => {
    const fetch = stubFetch();
    await writeRule(bench, { workout_exercise_id: "we-1" }, "   ", "new-id");
    expect(sent(fetch)).toEqual([
      { method: "DELETE", url: "/api/progression-rules/r-bench", body: null },
    ]);
  });

  it("writes nothing when the words are unchanged or there was nothing to clear", async () => {
    const fetch = stubFetch();
    await writeRule(strength, { activity_type: "strength" }, "Add 5 lb ", "new-id");
    await writeRule(undefined, { activity_type: "run" }, "", "new-id");
    expect(fetch).not.toHaveBeenCalled();
  });
});
