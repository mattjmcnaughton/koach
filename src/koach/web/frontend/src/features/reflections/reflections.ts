import type { Entry } from "@/features/log/measurements";

type Reflection = NonNullable<Entry["reflection"]>;

const RATINGS: [keyof Reflection & string, string][] = [
  ["energy", "Energy"],
  ["mood", "Mood"],
  ["soreness", "Soreness"],
  ["stress", "Stress"],
  ["sleep_quality", "Sleep"],
];

/**
 * A reflection's row in the log: "Energy 4 · Mood ≈3 · Sleep 2", with ≈ on an
 * agent's estimate (constitution 1.5). The note is the person's and can be
 * long, so the row only says there is one.
 */
export function reflectionRow(entry: Entry): { title: string; detail: string } | null {
  const reflection = entry.reflection;
  if (!reflection) return null;
  const rated = RATINGS.flatMap(([key, label]) => {
    const value = reflection[key];
    if (value == null) return [];
    return [`${label} ${reflection.estimated.includes(key) ? "≈" : ""}${value}`];
  });
  const detail = rated.join(" · ") || (reflection.note ? "A note" : "—");
  return { title: "Reflection", detail };
}
