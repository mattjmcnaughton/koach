import type { Entry } from "@/features/log/measurements";
import type { components } from "@/lib/api.gen";

export type Reflection = NonNullable<Entry["reflection"]>;
export type Rating = "energy" | "mood" | "soreness" | "stress" | "sleep_quality";
export type Ratings = Record<Rating, number | null>;

// The five ratings (LOG-6), each 1 to 5, with what each end means.
export const RATINGS: { id: Rating; label: string; short?: string; low: string; high: string }[] = [
  { id: "energy", label: "Energy", low: "Drained", high: "Energised" },
  { id: "mood", label: "Mood", low: "Low", high: "Great" },
  { id: "soreness", label: "Soreness", low: "None", high: "Very sore" },
  { id: "stress", label: "Stress", low: "Calm", high: "Stressed" },
  { id: "sleep_quality", label: "Sleep quality", short: "Sleep", low: "Poor", high: "Great" },
];

/**
 * A reflection's row in the log: "Energy 4 · Mood ≈3 · Sleep 2", with ≈ on an
 * agent's estimate (constitution 1.5). The note is the person's and can be
 * long, so the row only says there is one.
 */
export function reflectionRow(entry: Entry): { title: string; detail: string } | null {
  const reflection = entry.reflection;
  if (!reflection) return null;
  const rated = RATINGS.flatMap(({ id, label, short = label }) => {
    const value = reflection[id];
    if (value == null) return [];
    return [`${short} ${reflection.estimated.includes(id) ? "≈" : ""}${value}`];
  });
  const detail = rated.join(" · ") || (reflection.note ? "A note" : "—");
  return { title: "Reflection", detail };
}

/**
 * The body of an edit: only the ratings, note and time the person changed, so
 * a rating the agent estimated and the person left alone keeps its mark (1.5).
 */
export function reflectionEdit(
  saved: Reflection,
  savedTime: string,
  ratings: Ratings,
  note: string,
  time: string,
): components["schemas"]["ReflectionEdit"] {
  const body: components["schemas"]["ReflectionEdit"] = {};
  for (const { id } of RATINGS) if (ratings[id] !== saved[id]) body[id] = ratings[id];
  // Compared as shown, so a saved note with a trailing newline isn't rewritten unasked.
  if (note !== (saved.note ?? "")) body.note = note.trim() || null;
  if (time !== savedTime) body.local_time = time ? `${time}:00` : null;
  return body;
}
