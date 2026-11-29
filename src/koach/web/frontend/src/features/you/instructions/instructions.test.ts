import { describe, expect, it } from "vitest";
import { INSTRUCTIONS_MAX, instructionsSummary, lengthNote, tooLong } from "./instructions";

describe("lengthNote", () => {
  it("says nothing while the text is under 90% of the limit", () => {
    expect(lengthNote("a".repeat(53), 60)).toBeNull();
  });

  it("counts down from 90% of the limit, to none left at the limit", () => {
    expect(lengthNote("a".repeat(54), 60)).toBe("6 characters left");
    expect(lengthNote("a".repeat(59), 60)).toBe("1 character left");
    expect(lengthNote("a".repeat(60), 60)).toBe("0 characters left");
  });

  it("says how far over the text is, past the limit", () => {
    expect(lengthNote("a".repeat(61), 60)).toBe("1 character too long");
    expect(lengthNote("a".repeat(INSTRUCTIONS_MAX + 1234), INSTRUCTIONS_MAX)).toBe(
      "1,234 characters too long",
    );
  });

  // The server counts code points, so an emoji (two UTF-16 units) is one character.
  it("counts an emoji as one character, as the server does", () => {
    const text = "🏋".repeat(60);
    expect(text.length).toBe(120);
    expect(tooLong(text, 60)).toBe(false);
    expect(lengthNote(text, 60)).toBe("0 characters left");
    expect(tooLong(`${text}a`, 60)).toBe(true);
  });
});

describe("instructionsSummary", () => {
  it("shows the first line with words, without a heading's marks", () => {
    expect(instructionsSummary("\n\n## Training\nI lift on Mondays.")).toBe("Training");
  });

  it("says so when nothing is written", () => {
    expect(instructionsSummary("  \n ")).toBe("Not written yet");
  });
});
