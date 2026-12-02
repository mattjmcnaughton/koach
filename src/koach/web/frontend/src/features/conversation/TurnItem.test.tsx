import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AgentTurn } from "./TurnItem";

const turn = (text: string, external: boolean, status: "done" | "streaming") =>
  render(
    <AgentTurn
      name={external ? "Claude Code" : "Koach"}
      external={external}
      time="10:46"
      calls={[]}
      text={text}
      status={status}
      units="us"
      timeZone="America/New_York"
      kind="reply"
    />,
  ).container;

const TABLE = "| Day | Squat |\n| --- | --- |\n| 30 Nov | 100 kg |";

describe("AgentTurn", () => {
  it("renders Koach's words as Markdown, and an outside agent's as plain text (T86, Q3)", () => {
    const koach = turn(`**Up** at [x](https://example.com)\n\n${TABLE}\n\nDone.`, false, "done");
    expect(koach.querySelector("table")).not.toBeNull();
    expect(koach.querySelector("strong, a")).not.toBeNull();
    const other = turn(`**Up** at [x](https://example.com)\n\n${TABLE}`, true, "done");
    expect(other.querySelector("table, strong, a")).toBeNull();
    expect(other.textContent).toContain("**Up** at [x](https://example.com)");
  });

  it("shows a table still streaming as plain lines", () => {
    expect(turn(`Here:\n\n${TABLE}`, false, "streaming").querySelector("table")).toBeNull();
    expect(turn(`Here:\n\n${TABLE}`, false, "done").querySelector("table")).not.toBeNull();
  });
});
