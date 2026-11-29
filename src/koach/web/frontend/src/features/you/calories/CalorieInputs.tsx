import { type CalorieDraft, type Sex, activityLevels, dayBefore } from "./calories";

const field =
  "block min-h-11 w-full rounded-xl border border-edge bg-card px-3 text-base text-ink tabular-nums placeholder:text-faint";

const sexes: { value: Sex | ""; label: string }[] = [
  { value: "female", label: "Female" },
  { value: "male", label: "Male" },
  { value: "", label: "Not set" },
];

/**
 * The rest of the profile (ACC-3): what the calorie estimate needs. Each can stay
 * unset; the estimate then names what is missing instead of guessing (1.1).
 */
export function CalorieInputs({
  draft,
  setDraft,
  units,
  today,
}: {
  draft: CalorieDraft;
  setDraft: (draft: CalorieDraft) => void;
  units: "metric" | "us";
  today: string;
}) {
  const set = (changes: Partial<CalorieDraft>) => setDraft({ ...draft, ...changes });
  return (
    <fieldset className="space-y-4 border-t border-line pt-4">
      <legend className="sr-only">For your calorie estimate</legend>
      <div>
        <h3 className="text-sm font-semibold">For your calorie estimate</h3>
        <p className="text-xs text-muted">
          Used only to work out maintenance calories. Leave any of them unset.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <label htmlFor="birth-date" className="block text-sm font-semibold">
            Birth date
          </label>
          <input
            id="birth-date"
            type="date"
            max={dayBefore(today)}
            value={draft.birth_date}
            onChange={(event) => set({ birth_date: event.target.value })}
            className={field}
          />
        </div>

        <div className="space-y-1.5">
          <span id="height-label" className="block text-sm font-semibold">
            Height
          </span>
          {units === "metric" ? (
            <div className="flex items-center gap-2">
              <input
                aria-labelledby="height-label"
                inputMode="decimal"
                placeholder="180"
                value={draft.height_cm}
                onChange={(event) => set({ height_cm: event.target.value })}
                className={field}
              />
              <span className="shrink-0 text-sm text-muted">cm</span>
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-2">
              <div className="flex items-center gap-2">
                <input
                  aria-label="Height, feet"
                  inputMode="numeric"
                  placeholder="5"
                  value={draft.height_ft}
                  onChange={(event) => set({ height_ft: event.target.value })}
                  className={field}
                />
                <span className="shrink-0 text-sm text-muted">ft</span>
              </div>
              <div className="flex items-center gap-2">
                <input
                  aria-label="Height, inches"
                  inputMode="decimal"
                  placeholder="11"
                  value={draft.height_in}
                  onChange={(event) => set({ height_in: event.target.value })}
                  className={field}
                />
                <span className="shrink-0 text-sm text-muted">in</span>
              </div>
            </div>
          )}
        </div>
      </div>

      <fieldset className="space-y-1.5">
        <legend className="mb-1.5 text-sm font-semibold">Sex</legend>
        <div className="grid grid-cols-3 gap-2">
          {sexes.map((choice) => (
            <label
              key={choice.label}
              className="relative flex min-h-12 items-center justify-center rounded-xl border border-edge bg-card px-2 text-sm font-semibold text-ink transition-colors hover:bg-cream has-[:checked]:border-pine has-[:checked]:bg-pine-soft has-[:checked]:text-pine-strong"
            >
              <input
                type="radio"
                name="sex"
                value={choice.value}
                checked={draft.sex === choice.value}
                onChange={() => set({ sex: choice.value })}
                className="absolute inset-0 size-full cursor-pointer appearance-none rounded-xl"
              />
              {choice.label}
            </label>
          ))}
        </div>
        <p className="text-xs text-muted">The resting-energy formula differs by sex.</p>
      </fieldset>

      <div className="space-y-1.5">
        <label htmlFor="activity-level" className="block text-sm font-semibold">
          Activity level
        </label>
        <select
          id="activity-level"
          value={draft.activity_level}
          onChange={(event) =>
            set({ activity_level: event.target.value as CalorieDraft["activity_level"] })
          }
          className="block min-h-11 w-full rounded-xl border border-edge bg-card px-3 text-base text-ink"
        >
          <option value="">Not set</option>
          {activityLevels.map((level) => (
            <option key={level.value} value={level.value}>
              {level.label}
            </option>
          ))}
        </select>
        <p className="text-xs text-muted">
          {activityLevels.find((l) => l.value === draft.activity_level)?.line ??
            "How much you move in a usual week."}
        </p>
      </div>

      <div className="space-y-1.5">
        <label htmlFor="calorie-aim" className="block text-sm font-semibold">
          Calorie aim
        </label>
        <div className="flex items-center gap-2">
          <input
            id="calorie-aim"
            inputMode="numeric"
            placeholder="−500"
            value={draft.calorie_aim}
            onChange={(event) => set({ calorie_aim: event.target.value })}
            className={field}
          />
          <span className="shrink-0 text-sm text-muted">kcal a day</span>
        </div>
        <p className="text-xs text-muted">
          Against maintenance: −500 to eat 500 under it, 0 to hold, +300 to eat over.
        </p>
      </div>
    </fieldset>
  );
}
