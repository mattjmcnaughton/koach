import { apiFetch } from "@/lib/api";
import { useQuery } from "@tanstack/react-query";

export const remindersKey = ["reminders"] as const;

export function useReminders() {
  return useQuery({ queryKey: remindersKey, queryFn: () => apiFetch("/api/reminders") });
}

/** "18:00:00" → "18:00", as `<input type="time">` takes it. */
export function hhmm(value: string | null | undefined): string | null {
  return value ? value.slice(0, 5) : null;
}

/** "18:00" → "6:00 pm". */
export function spoken(value: string): string {
  const [h, m] = value.split(":").map(Number);
  const hour = h % 12 === 0 ? 12 : h % 12;
  return `${hour}:${String(m).padStart(2, "0")} ${h < 12 ? "am" : "pm"}`;
}

/** You's summary line: "Workout 6:00 pm · Logging 8:30 pm", or "Off". */
export function remindersSummary(data: {
  workout_at?: string | null;
  logging_at?: string | null;
}): string {
  const parts = [
    data.workout_at ? `Workout ${spoken(data.workout_at)}` : null,
    data.logging_at ? `Logging ${spoken(data.logging_at)}` : null,
  ].filter(Boolean);
  return parts.length ? parts.join(" · ") : "Off";
}
