import { apiFetch } from "@/lib/api";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { HabitNode } from "./format";

// The quiet Yes and No of a check-in (design.md, Answer button), on Season and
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
      className="-my-1 flex shrink-0 items-center gap-1.5"
      aria-label={`${node.habit.title}, ${which}`}
    >
      {set.isError && (
        <span role="alert" className="text-xs text-danger">
          Not saved
        </span>
      )}
      {([true, false] as const).map((value) => (
        <button
          key={String(value)}
          type="button"
          aria-pressed={answer === value}
          disabled={set.isPending}
          onClick={() => set.mutate(answer === value ? null : value)}
          className={`inline-flex min-h-11 min-w-11 items-center justify-center rounded-xl border px-3 text-xs font-semibold transition-colors disabled:opacity-60 ${
            answer === value
              ? value
                ? "border-pine bg-pine text-white"
                : "border-ink bg-ink text-cream"
              : "border-edge bg-card text-ink [@media(hover:hover)]:hover:bg-cream"
          }`}
        >
          {value ? "Yes" : "No"}
        </button>
      ))}
    </fieldset>
  );
}
