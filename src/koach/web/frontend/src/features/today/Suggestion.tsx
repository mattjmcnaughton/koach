import { type UsualMeal, usualMealsQuery } from "@/features/food/food";
import { apiFetch } from "@/lib/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useDayLog } from "./dayLog";
import { breakfastSuggestion, hourIn, timeIn } from "./today";

/** The device clock, ticking each minute, so the suggestion follows the hour. */
function useNow(): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 60_000);
    return () => clearInterval(timer);
  }, []);
  return now;
}

const chipClass =
  "inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-full bg-cream-deep px-3 text-xs font-semibold text-ink transition-[background-color,transform] active:scale-[0.98] disabled:opacity-60 [@media(hover:hover)]:hover:bg-line";

// At most one suggestion under Today's header: the usual breakfast, in the
// morning, until a breakfast is recorded, in one tap from opening the app
// (NFR-1). Everything else is added from the log's add row, the one place to
// add (Matt, 4 Dec). It reads nothing of its own: today's log and the usual
// meals are Today's reads, shared.
export function Suggestion({ today, zone }: { today: string; zone: string }) {
  const now = useNow();
  const log = useDayLog(today);
  // Without the usual meals the suggestion waits; the Food card says when they fail to load.
  const usual = useQuery(usualMealsQuery);
  const breakfast = useRecordBreakfast(today, zone);
  // Today's log says when today's log fails to load.
  if (!log.data) return null;
  const meal = breakfastSuggestion({
    hour: hourIn(zone, now),
    today: log.data.entries,
    usualMeals: usual.data?.usual_meals ?? [],
    usualBreakfastId: usual.data?.usual_breakfast_id,
  });
  if (!meal && !breakfast.isError) return null;
  return (
    <div className="pb-1">
      {/* A failure says so above the chip, where it is never scrolled out of view (NFR-3). */}
      {breakfast.isError && (
        <p role="alert" className="px-1 pt-1 text-xs font-semibold text-danger">
          Your breakfast wasn't saved. {meal ? "Tap it again." : "Add it from Today's log."}
        </p>
      )}
      {meal && (
        <button
          type="button"
          disabled={breakfast.isPending}
          onClick={() => breakfast.mutate(meal)}
          aria-label={`Record your usual breakfast, ${meal.name}`}
          className={chipClass}
        >
          <span className="size-1.5 shrink-0 rounded-full bg-pine" aria-hidden="true" />
          {meal.name}
        </button>
      )}
    </div>
  );
}

// The usual breakfast in one tap, with its own portions and marks (FOOD-4). The
// tap's entry ID and time are kept until it succeeds, so a retried tap records
// the meal once (constitution 3.4).
function useRecordBreakfast(date: string, zone: string) {
  const queryClient = useQueryClient();
  const attempt = useRef<{ id: string; time: string } | null>(null);
  return useMutation({
    mutationFn: (meal: UsualMeal) => {
      attempt.current ??= { id: crypto.randomUUID(), time: `${timeIn(zone)}:00` };
      const { id, time } = attempt.current;
      return apiFetch("/api/meals", {
        method: "post",
        body: {
          id,
          local_date: date,
          local_time: time,
          description: meal.name,
          usual_meal_id: meal.id,
        },
      });
    },
    onSuccess: async () => {
      attempt.current = null;
      await queryClient.invalidateQueries({ queryKey: ["entries"] });
    },
  });
}
