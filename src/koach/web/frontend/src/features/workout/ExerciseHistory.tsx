import { Chart } from "@/features/charts/Chart";
import { useSeries } from "@/features/charts/useSeries";
import type { Goal } from "@/features/season/format";
import { shortDate } from "@/features/season/format";
import { type Exercise, type Units, readLoad } from "@/features/training/training";
import { apiFetch } from "@/lib/api";
import { useQuery } from "@tanstack/react-query";
import { historyGrid, setShort } from "./live";

/** Phone: the three newest sessions; a wide screen: four. */
const SESSIONS = 4;
const column = (i: number, count: number) => (i < count - 3 ? "hidden wide:table-cell" : "");

/**
 * An exercise's history on the live screen, opened from its History button:
 * its estimated 1RM over the season with the goal dashed, then its last few
 * finished sessions set by set, warm-ups banded, then the notes written on
 * it in them, newest first. A workout in progress is in none of these until
 * it's finished.
 */
export function ExerciseHistory({
  exercise,
  goal,
  units,
}: {
  exercise: Exercise;
  goal: Goal | null;
  units: Units;
}) {
  const charted = exercise.measured_by === "reps" && exercise.load_convention !== "bodyweight_plus";
  const sessions = useQuery({
    queryKey: ["entries", "exercise-history", exercise.id],
    queryFn: () =>
      apiFetch("/api/training-sessions", {
        query: { exercise_id: exercise.id, limit: String(SESSIONS) },
      }),
  });
  const failed = sessions.isError;
  const found = [...(sessions.data?.training_sessions ?? [])].reverse();
  const rows = historyGrid(found, exercise.id);
  const notes = found
    .map((s) => ({
      day: s.local_date,
      id: s.id,
      note: s.exercise_notes?.find((n) => n.exercise_id === exercise.id)?.note,
    }))
    .filter((n) => n.note)
    .reverse();
  return (
    <div className="space-y-3 rounded-2xl bg-cream px-3 py-3">
      {charted && <E1rmChart exercise={exercise} goal={goal} units={units} />}
      <div>
        <p className="mb-1 text-sm font-semibold">Recent sessions</p>
        {failed ? (
          <p role="alert" className="text-sm text-danger">
            Koach couldn't load the recent sessions.
          </p>
        ) : !sessions.data ? (
          <p className="text-sm text-muted">Loading…</p>
        ) : found.length === 0 ? (
          <p className="text-sm text-muted">No finished sessions of {exercise.name} yet.</p>
        ) : (
          <table
            aria-label={`${exercise.name} recent sessions`}
            className="w-full border-collapse text-sm whitespace-nowrap tabular-nums"
          >
            <thead>
              <tr className="text-left text-xs text-muted">
                <th scope="col" className="w-10 py-1 font-medium">
                  Set
                </th>
                {found.map((s, i) => (
                  <th
                    key={s.id}
                    scope="col"
                    className={`px-1 font-medium ${column(i, found.length)}`}
                  >
                    {shortDate(s.local_date)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr
                  key={`${row.warmUp}-${row.nth}`}
                  className={`border-t border-line ${row.warmUp ? "bg-sage-soft/60" : ""}`}
                >
                  <th
                    scope="row"
                    className={`py-1.5 pl-1 text-left text-xs font-semibold ${row.warmUp ? "text-sage" : ""}`}
                  >
                    {row.warmUp ? `W${row.nth}` : row.nth}
                  </th>
                  {row.cells.map((set, i) => (
                    <td
                      key={found[i].id}
                      className={`px-1 ${row.warmUp ? "text-faint" : "text-ink"} ${column(i, found.length)}`}
                    >
                      {set ? setShort(set, exercise, units) : "–"}
                    </td>
                  ))}
                </tr>
              ))}
              {charted && (
                <tr className="border-t border-line text-xs text-muted">
                  <th scope="row" className="py-1.5 pl-1 text-left font-normal">
                    e1RM
                  </th>
                  {found.map((s, i) => {
                    const best = Math.max(
                      0,
                      ...s.sets
                        .filter((set) => set.exercise_id === exercise.id)
                        .map((set) => Number(set.estimated_one_rep_max_kg ?? 0)),
                    );
                    return (
                      <td key={s.id} className={`px-1 ${column(i, found.length)}`}>
                        {best ? readLoad(String(best), exercise.unit) : "–"}
                      </td>
                    );
                  })}
                </tr>
              )}
            </tbody>
          </table>
        )}
        {notes.length > 0 && (
          <ul aria-label={`${exercise.name} notes`} className="mt-2 space-y-1 text-sm">
            {notes.map((n) => (
              <li key={n.id} className="break-words whitespace-pre-line">
                <span className="text-xs font-semibold text-muted">{shortDate(n.day)} · </span>
                {n.note}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

/**
 * The goal as an estimated 1RM, so it can sit on the same line: the load at
 * its reps by Epley, as the server estimates a set (display only).
 */
function goalLine(goal: Goal | null): string | null {
  if (goal?.reads !== "personal_record" || goal.reps == null || goal.reps > 10) return null;
  return String(Number(goal.threshold) * (1 + goal.reps / 30));
}

function E1rmChart({
  exercise,
  goal,
  units,
}: {
  exercise: Exercise;
  goal: Goal | null;
  units: Units;
}) {
  // The last eight weeks, so recent sessions spread across the line.
  const start = new Date(Date.now() - 56 * 864e5).toLocaleDateString("en-CA");
  const series = useSeries({ kind: "exercise_e1rm", exercise_id: exercise.id, start });
  if (series.isError) {
    return (
      <p role="alert" className="text-sm text-danger">
        Koach couldn't load the chart.
      </p>
    );
  }
  if (!series.data) return <div className="h-44" aria-hidden="true" />;
  const threshold = goalLine(goal);
  return (
    <div>
      <p className="mb-1 text-sm font-semibold">Estimated 1RM</p>
      <Chart
        series={{
          ...series.data,
          title: `${exercise.name} estimated 1RM`,
          threshold: threshold ?? series.data.threshold,
          direction: threshold ? "at_least" : series.data.direction,
        }}
        units={units}
      />
    </div>
  );
}
