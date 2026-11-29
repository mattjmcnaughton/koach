import { useState } from "react";
import { ExerciseLibrarySheet } from "./ExerciseLibrarySheet";
import { Plus, TrainingSheet } from "./TrainingSheet";
import { WorkoutsSheet } from "./WorkoutsSheet";
import type { Units } from "./training";

// Today's training: Log workout opens the session sheet, and Exercise library
// opens the library with each exercise's personal records (TRN-1, TRN-5, TRN-8),
// and Workouts opens the workout templates (TRN-3).
export function TrainingQuickAdd({ date, units }: { date: string; units: Units }) {
  const [sheet, setSheet] = useState<"session" | "library" | "workouts" | null>(null);
  return (
    <section
      aria-labelledby="training-title"
      className="flex flex-wrap items-center justify-between gap-2 rounded-3xl bg-card p-4 shadow-soft"
    >
      <h2 id="training-title" className="font-display text-lg font-semibold">
        Training
      </h2>
      <div className="-mr-2 flex gap-1">
        <button
          type="button"
          onClick={() => setSheet("workouts")}
          className="inline-flex min-h-11 items-center rounded-2xl px-3 text-sm font-semibold text-pine-strong [@media(hover:hover)]:hover:bg-pine-soft"
        >
          Workouts
        </button>
        <button
          type="button"
          onClick={() => setSheet("library")}
          className="inline-flex min-h-11 items-center rounded-2xl px-3 text-sm font-semibold text-pine-strong [@media(hover:hover)]:hover:bg-pine-soft"
        >
          Exercise library
        </button>
        <button
          type="button"
          onClick={() => setSheet("session")}
          className="inline-flex min-h-11 items-center gap-1.5 rounded-2xl px-3 text-sm font-semibold text-pine-strong [@media(hover:hover)]:hover:bg-pine-soft"
        >
          <Plus />
          Log workout
        </button>
      </div>
      {sheet === "session" && (
        <TrainingSheet date={date} units={units} onClose={() => setSheet(null)} />
      )}
      {sheet === "library" && <ExerciseLibrarySheet onClose={() => setSheet(null)} />}
      {sheet === "workouts" && <WorkoutsSheet onClose={() => setSheet(null)} />}
    </section>
  );
}
