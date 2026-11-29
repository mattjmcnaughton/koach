import { apiFetch } from "@/lib/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { DrinkSheet } from "./DrinkSheet";
import { FailureNote } from "./FoodDialog";
import { MealSheet } from "./MealSheet";
import { type Units, type UsualMeal, nutrientText } from "./food";

// Today's food: Add meal, Add drink, and each usual meal as a chip that records it
// in one tap with its own portions and marks (FOOD-4, D5). A tap's entry ID and
// time are kept until it succeeds, so a retried tap repeats the same create and
// records the meal once (3.4).
export function FoodQuickAdd({ date, units }: { date: string; units: Units }) {
  const [sheet, setSheet] = useState<"meal" | "drink" | null>(null);
  const usual = useQuery({
    queryKey: ["usual-meals"],
    queryFn: () => apiFetch("/api/usual-meals"),
  });
  return (
    <section aria-labelledby="food-title" className="space-y-3 rounded-3xl bg-card p-4 shadow-soft">
      <div className="flex items-center justify-between gap-2">
        <h2 id="food-title" className="font-display text-lg font-semibold">
          Food
        </h2>
        <div className="-mr-2 flex gap-1">
          {(["meal", "drink"] as const).map((kind) => (
            <button
              key={kind}
              type="button"
              onClick={() => setSheet(kind)}
              className="inline-flex min-h-11 items-center gap-1.5 rounded-2xl px-3 text-sm font-semibold text-pine-strong [@media(hover:hover)]:hover:bg-pine-soft"
            >
              <svg viewBox="0 0 24 24" aria-hidden="true" className="size-4" fill="none">
                <path
                  d="M12 5v14M5 12h14"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                />
              </svg>
              {kind === "meal" ? "Add meal" : "Add drink"}
            </button>
          ))}
        </div>
      </div>
      {usual.isError ? (
        <div role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
          <p>Koach couldn't load your usual meals.</p>
          <button
            type="button"
            onClick={() => usual.refetch()}
            className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
          >
            Load again
          </button>
        </div>
      ) : usual.data && usual.data.usual_meals.length > 0 ? (
        <ul aria-label="Usual meals" className="flex flex-wrap gap-2">
          {usual.data.usual_meals.map((meal) => (
            <li key={meal.id}>
              <UsualMealChip date={date} meal={meal} />
            </li>
          ))}
        </ul>
      ) : null}
      {sheet === "meal" && <MealSheet date={date} onClose={() => setSheet(null)} />}
      {sheet === "drink" && <DrinkSheet date={date} units={units} onClose={() => setSheet(null)} />}
    </section>
  );
}

function UsualMealChip({ date, meal }: { date: string; meal: UsualMeal }) {
  const queryClient = useQueryClient();
  const attempt = useRef<{ id: string; time: string } | null>(null);
  const record = useMutation({
    mutationFn: () => {
      attempt.current ??= {
        id: crypto.randomUUID(),
        time: `${new Date().toTimeString().slice(0, 5)}:00`,
      };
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
      // The next tap records another meal.
      attempt.current = null;
      await queryClient.invalidateQueries({ queryKey: ["entries"] });
    },
  });
  const calories = nutrientText(meal.totals, "calories");
  return (
    <div className="space-y-1">
      <button
        type="button"
        disabled={record.isPending}
        onClick={() => record.mutate()}
        aria-label={`Record ${meal.name}${calories ? `, ${calories}` : ""}`}
        className="inline-flex min-h-11 items-center gap-2 rounded-full bg-pine-soft px-4 text-sm font-semibold text-pine-strong transition-[background-color,transform] active:scale-[0.98] disabled:opacity-60 [@media(hover:hover)]:hover:bg-cream-deep"
      >
        {meal.name}
        {calories && (
          <span className="text-xs font-normal text-muted tabular-nums">{calories}</span>
        )}
      </button>
      {record.isError && <FailureNote>That didn't reach Koach. Tap it again.</FailureNote>}
    </div>
  );
}
