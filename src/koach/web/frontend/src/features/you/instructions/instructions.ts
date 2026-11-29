// The person's Instructions (AGT-23, TDD 8b): one Markdown document the agent
// follows every Turn. Only the person writes it, from this browser session.
import { type ApiResult, apiFetch } from "@/lib/api";
import { useQuery } from "@tanstack/react-query";

export type Instructions = ApiResult<"/api/agent/instructions">;

/** The server's limit, `INSTRUCTIONS_MAX` in models/agent_instructions.py. */
export const INSTRUCTIONS_MAX = 20_000;

export const instructionsKey = ["agent-instructions"] as const;

export function useInstructions() {
  return useQuery({
    queryKey: instructionsKey,
    queryFn: () => apiFetch("/api/agent/instructions"),
    retry: false,
  });
}

/**
 * What a field says about its length, or null while it is far from the limit:
 * "120 characters left" from 90% of the limit, then "35 characters too long".
 * Counts code points, as the server does, so an emoji is one character.
 */
export function lengthNote(text: string, max: number): string | null {
  const length = [...text].length;
  if (length > max) {
    const over = length - max;
    return `${over.toLocaleString("en-US")} ${over === 1 ? "character" : "characters"} too long`;
  }
  if (length < max * 0.9) return null;
  const left = max - length;
  return `${left.toLocaleString("en-US")} ${left === 1 ? "character" : "characters"} left`;
}

export function tooLong(text: string, max: number): boolean {
  return [...text].length > max;
}

/** You's summary: "Not written yet", or the first line, as written. */
export function instructionsSummary(text: string): string {
  const first = text
    .split("\n")
    .map((line) => line.replace(/^#+\s*/, "").trim())
    .find((line) => line !== "");
  return first ?? "Not written yet";
}
