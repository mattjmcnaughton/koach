import { ApiError, apiFetch } from "@/lib/api";
import { sectionTitle } from "@/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  type CalorieTarget,
  activityLabel,
  adoptedLine,
  alreadyAdopted,
  kcal,
  plain,
  weightAside,
} from "./calories";

export const calorieTargetKey = ["calorie-target"] as const;

/**
 * Maintenance calories and the suggested calorie target, with the calculation,
 * and Adopt (ACC-5, ACC-6, UI-8). Worked out by Koach on every read; nothing
 * here is stored but the habit target Adopt sets.
 */
export function CalorieSection() {
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => apiFetch("/api/profile") });
  const units = profile.data?.units ?? "metric";
  const found = useQuery({
    queryKey: calorieTargetKey,
    queryFn: () => apiFetch("/api/calorie-target"),
  });
  return (
    <section
      id="calories"
      aria-labelledby="calories-title"
      className="scroll-mt-20 rounded-3xl bg-card p-4 shadow-soft"
    >
      <h2 id="calories-title" className={sectionTitle}>
        Calories
      </h2>
      {found.data ? (
        <Calculation found={found.data} units={units} />
      ) : found.isError ? (
        <div role="alert" className="mt-2 rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
          <p>Koach couldn't work out your calories.</p>
          <button
            type="button"
            onClick={() => found.refetch()}
            className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
          >
            Load again
          </button>
        </div>
      ) : (
        <p className="mt-1 text-sm text-muted">Loading…</p>
      )}
    </section>
  );
}

function Calculation({ found, units }: { found: CalorieTarget; units: "metric" | "us" }) {
  const { inputs } = found;
  if (found.maintenance_kcal == null) {
    return (
      <div className="mt-2 space-y-2">
        <p className="text-sm text-muted">Koach estimates maintenance calories from:</p>
        <ul className="space-y-1">
          {found.missing.map((m) => (
            <li
              key={m.input}
              className="flex items-center gap-2 rounded-xl bg-cream px-3 py-2 text-sm text-ink"
            >
              <span aria-hidden="true" className="size-1.5 rounded-full bg-faint" />
              {m.line}
            </li>
          ))}
        </ul>
        <p className="text-xs text-muted">{hint(found.missing.map((m) => m.input))}</p>
      </div>
    );
  }
  const approx = found.estimated ? "≈ " : "";
  const sexStep = inputs.sex === "male" ? "+ 5" : "− 161";
  return (
    <div className="mt-2 space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <Figure label="Maintenance" value={`${approx}${kcal(found.maintenance_kcal)}`} />
        {found.target_kcal != null ? (
          <Figure label="Suggested target" value={`${approx}${kcal(found.target_kcal)}`} strong />
        ) : (
          <div className="rounded-2xl border border-dashed border-line-strong px-3 py-2.5">
            <p className="text-xs font-semibold text-muted">Suggested target</p>
            <p className="mt-0.5 text-sm text-muted">
              Add a calorie aim to your profile for a target.
            </p>
          </div>
        )}
      </div>

      <details className="group rounded-2xl bg-cream px-3 py-2 text-sm">
        <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between font-semibold">
          How Koach worked it out
          <span
            aria-hidden="true"
            className="text-muted transition-transform group-open:rotate-180"
          >
            ▾
          </span>
        </summary>
        <ol className="space-y-2 pb-2 text-ink">
          <li>
            <p className="text-xs text-muted">Resting energy (Mifflin–St Jeor)</p>
            <p className="tabular-nums">
              10 × {plain(inputs.weight_kg)} kg{weightAside(inputs.weight_kg ?? "0", units)} + 6.25
              × {plain(inputs.height_cm)} cm − 5 × {inputs.age} years {sexStep} ={" "}
              {plain(found.resting_kcal)} kcal
            </p>
          </li>
          <li>
            <p className="text-xs text-muted">
              × {plain(inputs.activity_factor, 3)},{" "}
              {inputs.activity_level ? activityLabel(inputs.activity_level).toLowerCase() : ""}
            </p>
            <p className="tabular-nums">
              {plain(found.maintenance_exact_kcal)} → {kcal(found.maintenance_kcal)} kcal, to the
              nearest 50
            </p>
          </li>
          {found.target_kcal != null && inputs.calorie_aim != null && (
            <li>
              <p className="text-xs text-muted">Your calorie aim</p>
              <p className="tabular-nums">
                {kcal(found.maintenance_kcal)} {inputs.calorie_aim < 0 ? "−" : "+"}{" "}
                {kcal(Math.abs(inputs.calorie_aim))} ≈ {kcal(found.target_kcal)} kcal
              </p>
            </li>
          )}
        </ol>
        <p className="pb-2 text-xs text-muted">
          {found.estimated
            ? "Your latest weight is an estimate, so this is too. "
            : `From your weigh-in on ${shortDay(inputs.weight_on)}. `}
          Calories burned in training aren't added back.
        </p>
      </details>

      {found.target_kcal != null && <Adopt found={found} value={found.target_kcal} />}
    </div>
  );
}

function hint(missing: string[]): string {
  const weight = missing.includes("weight");
  if (weight && missing.length === 1) return "Weigh in above. Koach won't guess.";
  if (weight) return "Weigh in above, and fill in the rest in your profile. Koach won't guess.";
  return "Fill these in in your profile. Koach won't guess.";
}

function Figure({ label, value, strong }: { label: string; value: string; strong?: boolean }) {
  return (
    <div className={`rounded-2xl px-3 py-2.5 ${strong ? "bg-pine-soft" : "bg-cream"}`}>
      <p className={`text-xs font-semibold ${strong ? "text-pine-strong" : "text-muted"}`}>
        {label}
      </p>
      <p className="text-stat font-semibold tabular-nums">
        <span>{value}</span>{" "}
        <span className="font-sans text-sm font-normal text-muted">kcal a day</span>
      </p>
    </div>
  );
}

function shortDay(iso: string | null): string {
  if (!iso) return "";
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString("en-US", {
    weekday: "short",
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
}

function Adopt({ found, value }: { found: CalorieTarget; value: number }) {
  const client = useQueryClient();
  // With one calorie habit it is the one; with several, the person picks.
  const [picked, setPicked] = useState<string | null>(null);
  const chosen = found.habits.length === 1 ? found.habits[0].habit_id : picked;
  const adopt = useMutation({
    mutationFn: (habit_id: string) =>
      apiFetch("/api/calorie-target/adopt", { method: "post", body: { habit_id } }),
    onSuccess: (result) => {
      client.setQueryData(calorieTargetKey, result.calorie_target);
      // Today and Season read the habit's target.
      client.invalidateQueries({ queryKey: ["season"] });
      client.invalidateQueries({ queryKey: ["entries", "progress"] });
    },
  });

  if (found.habits.length === 0) {
    return (
      <p className="rounded-xl bg-cream px-3 py-2 text-sm text-muted">
        To adopt it, add a day habit that sums calories to your season first.
      </p>
    );
  }
  const habit = found.habits.find((h) => h.habit_id === chosen);
  const inUse = habit != null && alreadyAdopted(habit, value);
  return (
    <div className="space-y-3">
      {found.habits.length > 1 && (
        <fieldset className="space-y-1.5">
          <legend className="mb-1.5 text-sm font-semibold">Adopt it into</legend>
          {found.habits.map((h) => (
            <label
              key={h.habit_id}
              className="relative flex min-h-12 items-center rounded-2xl bg-cream-deep px-3 text-sm font-semibold text-ink transition-colors has-[:checked]:bg-pine-soft has-[:checked]:text-pine-strong"
            >
              <input
                type="radio"
                name="calorie-habit"
                checked={chosen === h.habit_id}
                onChange={() => {
                  setPicked(h.habit_id);
                  adopt.reset();
                }}
                className="absolute inset-0 size-full cursor-pointer appearance-none rounded-xl"
              />
              {h.title}
            </label>
          ))}
        </fieldset>
      )}
      {adopt.isError && (
        <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
          {adopt.error instanceof ApiError && adopt.error.status === 409
            ? adopt.error.message
            : "That didn't reach Koach. Nothing changed; try again."}
        </p>
      )}
      {habit && inUse ? (
        <output className="block text-sm text-pine-strong">
          {adopt.isSuccess ? "Adopted. " : ""}
          {habit.title} is {adoptedLine(habit, value)} a day from today.
        </output>
      ) : habit ? (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm text-muted">
            Sets {habit.title} to {adoptedLine(habit, value)} a day from today. Earlier days keep
            their target.
          </p>
          <button
            type="button"
            onClick={() => adopt.mutate(habit.habit_id)}
            disabled={adopt.isPending}
            className="inline-flex min-h-11 items-center justify-center rounded-2xl bg-pine px-5 text-sm font-semibold text-on-pine transition-[background-color,transform] hover:brightness-110 active:scale-[0.98] disabled:opacity-50"
          >
            {adopt.isPending ? "Adopting…" : adopt.isError ? "Adopt again" : "Adopt"}
          </button>
        </div>
      ) : null}
    </div>
  );
}
