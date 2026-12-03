import { apiFetch } from "@/lib/api";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { HabitNode } from "./format";

// The quiet Yes | No of a check-in (design.md, Segmented), on Season and
// Today. Pressing the answer already given clears it: unanswered is unknown,
// never no (SEA-5).
export function Answer({ node, today }: { node: HabitNode; today: string }) {
  const queryClient = useQueryClient();
  const answer = node.check_in?.answer;
  const set = useMutation({
    mutationFn: (value: boolean | null) =>
      value === null
        ? apiFetch("/api/habits/{habit_id}/check-ins/{day}", {
            method: "delete",
            params: { habit_id: node.habit.id, day: today },
          })
        : apiFetch("/api/habits/{habit_id}/check-ins/{day}", {
            method: "put",
            params: { habit_id: node.habit.id, day: today },
            body: { id: crypto.randomUUID(), answer: value },
          }),
    // Today and Week read progress under "entries", Season under "season".
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ["season"] }),
        queryClient.invalidateQueries({ queryKey: ["entries", "progress"] }),
      ]),
  });
  const which = node.habit.period === "day" ? "today" : "this week";
  return (
    <fieldset
      className="flex shrink-0 items-center gap-2"
      aria-label={`${node.habit.title}, ${which}`}
    >
      {set.isError && (
        <span role="alert" className="text-xs text-danger">
          Not saved
        </span>
      )}
      <span className="inline-flex gap-0.5 rounded-[0.5625rem] bg-cream-deep p-0.5">
        {([true, false] as const).map((value) => (
          <button
            key={String(value)}
            type="button"
            aria-pressed={answer === value}
            disabled={set.isPending}
            onClick={() => set.mutate(answer === value ? null : value)}
            className={`tap-44 inline-flex h-8 min-w-11 items-center justify-center rounded-[0.4375rem] px-3 text-sm font-semibold transition-[background-color,color,box-shadow] duration-150 disabled:opacity-60 ${
              answer === value
                ? `bg-card shadow-soft ${value ? "text-pine-strong" : "text-ink"}`
                : "text-muted [@media(hover:hover)]:hover:text-ink"
            }`}
          >
            {value ? "Yes" : "No"}
          </button>
        ))}
      </span>
    </fieldset>
  );
}
