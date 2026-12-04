import { apiFetch } from "@/lib/api";
import type { components } from "@/lib/api.gen";
import { Field, MoreOptions, Segmented, Sheet, inputClass, saveLabel } from "@/ui";
import { useState } from "react";
import { HabitChart } from "./GoalChart";
import type { Habit, Target, Units } from "./format";
import { blankToNull, decimal, useSave } from "./ui";

type HabitIn = components["schemas"]["HabitIn"];

type Tracks =
  | "check_in"
  | "training"
  | "meals"
  | "calories"
  | "protein"
  | "carbs"
  | "fat"
  | "food_label"
  | "steps"
  | "sleep";

const TRACKS: [Tracks, string][] = [
  ["check_in", "Yes or no (a check-in)"],
  ["training", "Training sessions"],
  ["meals", "Meals"],
  ["calories", "Calories"],
  ["protein", "Protein"],
  ["carbs", "Carbs"],
  ["fat", "Fat"],
  ["food_label", "Portions with a food label"],
  ["steps", "Steps"],
  ["sleep", "Sleep"],
];

function measureOf(
  tracks: Tracks,
  activity: NonNullable<HabitIn["activity_type"]> | "",
  label: NonNullable<HabitIn["food_label"]>,
): Pick<
  HabitIn,
  "measure" | "matcher" | "activity_type" | "nutrient" | "food_label" | "measurement_kind"
> {
  switch (tracks) {
    case "check_in":
      return { measure: "check_in" };
    case "training":
      return {
        measure: "count",
        matcher: "training",
        activity_type: activity || null,
      };
    case "meals":
      return { measure: "count", matcher: "meals" };
    case "steps":
    case "sleep":
      return { measure: "amount", matcher: "measurement", measurement_kind: tracks };
    case "food_label":
      return {
        measure: "amount",
        matcher: "food_label",
        food_label: label,
      };
    default:
      return { measure: "amount", matcher: "nutrient", nutrient: tracks };
  }
}

type Direction = "none" | "at_least" | "at_most" | "about";

function TargetFields({
  direction,
  setDirection,
  value,
  setValue,
  tolerance,
  setTolerance,
}: {
  direction: Direction;
  setDirection: (d: Direction) => void;
  value: string;
  setValue: (v: string) => void;
  tolerance: string;
  setTolerance: (v: string) => void;
}) {
  return (
    <>
      <Segmented
        legend="Target"
        columns={4}
        value={direction}
        options={[
          ["none", "None"],
          ["at_least", "At least"],
          ["at_most", "At most"],
          ["about", "About"],
        ]}
        onChange={setDirection}
      />
      {direction !== "none" && (
        <div className={`grid gap-3 ${direction === "about" ? "grid-cols-2" : "grid-cols-1"}`}>
          <Field label="Target number">
            {(fid) => (
              <input
                id={fid}
                inputMode="decimal"
                value={value}
                onChange={(e) => setValue(e.target.value)}
                className={`${inputClass} tabular-nums`}
              />
            )}
          </Field>
          {direction === "about" && (
            <Field label="Give or take">
              {(fid) => (
                <input
                  id={fid}
                  inputMode="decimal"
                  value={tolerance}
                  onChange={(e) => setTolerance(e.target.value)}
                  className={`${inputClass} tabular-nums`}
                />
              )}
            </Field>
          )}
        </div>
      )}
    </>
  );
}

function targetBody(direction: Direction, value: string, tolerance: string) {
  if (direction === "none") return {};
  return {
    value: decimal(value),
    direction,
    tolerance: direction === "about" ? decimal(tolerance) : null,
  };
}

type Preset = {
  title: string;
  period: HabitIn["period"];
  tracks: Tracks;
  activity?: NonNullable<HabitIn["activity_type"]>;
  value: string;
};

// The habits most seasons start with, filled in with one tap (T75); every
// field stays editable before adding.
export const PRESETS: Preset[] = [
  { title: "Lift 3× a week", period: "week", tracks: "training", activity: "strength", value: "3" },
  { title: "Run 3× a week", period: "week", tracks: "training", activity: "run", value: "3" },
  { title: "8,000 steps", period: "day", tracks: "steps", value: "8000" },
  { title: "7 h sleep", period: "day", tracks: "sleep", value: "7" },
];

/** A preset as the habit it adds, with no cue (T75). */
export function presetHabit(preset: Preset, id: string, systemId: string): HabitIn {
  return {
    id,
    system_id: systemId,
    title: preset.title,
    period: preset.period,
    ...measureOf(preset.tracks, preset.activity ?? "", "vegetable"),
    target: { value: preset.value, direction: "at_least" },
  };
}

// "Add habit" sits on its system, which becomes the habit's home (T75).
export function AddHabitSheet({
  system,
  onClose,
}: {
  system: { id: string; title: string };
  onClose: () => void;
}) {
  const [id] = useState(() => crypto.randomUUID());
  const [title, setTitle] = useState("");
  const [cue, setCue] = useState("");
  const [period, setPeriod] = useState<HabitIn["period"]>("day");
  const [tracks, setTracks] = useState<Tracks>("steps");
  const [activity, setActivity] = useState<NonNullable<HabitIn["activity_type"]> | "">("");
  const [label, setLabel] = useState<NonNullable<HabitIn["food_label"]>>("vegetable");
  const [direction, setDirection] = useState<Direction>("at_least");
  const [value, setValue] = useState("");
  const [tolerance, setTolerance] = useState("");
  const usePreset = (preset: Preset) => {
    setTitle(preset.title);
    setPeriod(preset.period);
    setTracks(preset.tracks);
    setActivity(preset.activity ?? "");
    setDirection("at_least");
    setValue(preset.value);
  };
  const save = useSave(
    () =>
      apiFetch("/api/habits", {
        method: "post",
        body: {
          id,
          system_id: system.id,
          title,
          cue: blankToNull(cue),
          period,
          ...measureOf(tracks, activity, label),
          target:
            tracks === "check_in" || direction === "none"
              ? null
              : targetBody(direction, value, tolerance),
        },
      }),
    onClose,
  );
  return (
    <Sheet
      title="Add habit"
      busy={save.isPending}
      error={save.error}
      submitLabel={saveLabel("Add habit", save.isPending, save.error)}
      onSubmit={() => save.mutate()}
      onClose={onClose}
    >
      <p className="-mt-2 text-sm text-muted">In {system.title}</p>
      <fieldset>
        <legend className="mb-1.5 text-sm font-semibold">Start from</legend>
        <div className="flex flex-wrap gap-2">
          {PRESETS.map((preset) => (
            <button
              key={preset.title}
              type="button"
              aria-pressed={title === preset.title}
              onClick={() => usePreset(preset)}
              className={`inline-flex min-h-11 items-center rounded-full border px-3.5 text-sm font-semibold transition-[background-color,border-color,color,transform] duration-300 active:scale-95 ${
                title === preset.title
                  ? "border-transparent bg-pine-soft text-pine-strong"
                  : "border-transparent bg-cream-deep text-ink [@media(hover:hover)]:hover:bg-line"
              }`}
            >
              {preset.title}
            </button>
          ))}
        </div>
      </fieldset>
      <Field label="Habit">
        {(fid) => (
          <input
            id={fid}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            className={inputClass}
            placeholder="8,000 steps"
          />
        )}
      </Field>
      <Segmented
        legend="Each"
        value={period}
        options={[
          ["day", "Day"],
          ["week", "Week"],
        ]}
        onChange={setPeriod}
      />
      <Field label="What it tracks">
        {(fid) => (
          <select
            id={fid}
            value={tracks}
            onChange={(e) => setTracks(e.target.value as Tracks)}
            className={inputClass}
          >
            {TRACKS.map(([choice, text]) => (
              <option key={choice} value={choice}>
                {text}
              </option>
            ))}
          </select>
        )}
      </Field>
      {tracks === "training" && (
        <Field label="Activity">
          {(fid) => (
            <select
              id={fid}
              value={activity}
              onChange={(e) => setActivity(e.target.value as typeof activity)}
              className={inputClass}
            >
              <option value="">Any training</option>
              {["strength", "ride", "run", "walk", "ruck", "other"].map((a) => (
                <option key={a} value={a}>
                  {a.charAt(0).toUpperCase() + a.slice(1)}
                </option>
              ))}
            </select>
          )}
        </Field>
      )}
      {tracks === "food_label" && (
        <Field label="Food label">
          {(fid) => (
            <select
              id={fid}
              value={label}
              onChange={(e) => setLabel(e.target.value as typeof label)}
              className={inputClass}
            >
              {[
                ["vegetable", "Vegetable"],
                ["fruit", "Fruit"],
                ["whole_grain", "Whole grain"],
                ["legume", "Legume"],
                ["ultra_processed", "Ultra-processed"],
              ].map(([v, t]) => (
                <option key={v} value={v}>
                  {t}
                </option>
              ))}
            </select>
          )}
        </Field>
      )}
      {tracks !== "check_in" && (
        <TargetFields
          direction={direction}
          setDirection={setDirection}
          value={value}
          setValue={setValue}
          tolerance={tolerance}
          setTolerance={setTolerance}
        />
      )}
      <MoreOptions filled={cue.trim() !== ""}>
        <Field label="Cue (optional)" hint="When, where or after what it happens.">
          {(fid) => (
            <input
              id={fid}
              value={cue}
              onChange={(e) => setCue(e.target.value)}
              className={inputClass}
              placeholder="after my morning coffee"
            />
          )}
        </Field>
      </MoreOptions>
    </Sheet>
  );
}

export function EditHabitSheet({
  habit,
  target,
  today,
  units,
  onClose,
}: {
  habit: Habit;
  target: Target | null;
  today: string;
  units: Units;
  onClose: () => void;
}) {
  const [title, setTitle] = useState(habit.title);
  const [cue, setCue] = useState(habit.cue ?? "");
  const initialDirection: Direction = target?.direction ?? "none";
  const [direction, setDirection] = useState<Direction>(initialDirection);
  const [targetTouched, setTargetTouched] = useState(false);
  const touched =
    <T,>(set: (value: T) => void) =>
    (value: T) => {
      setTargetTouched(true);
      set(value);
    };
  const [value, setValue] = useState(target?.value ? String(Number(target.value)) : "");
  const [tolerance, setTolerance] = useState(
    target?.tolerance ? String(Number(target.tolerance)) : "",
  );
  const [removing, setRemoving] = useState(false);
  const save = useSave(async () => {
    if (removing)
      return apiFetch("/api/habits/{habit_id}", {
        method: "delete",
        params: { habit_id: habit.id },
      });
    await apiFetch("/api/habits/{habit_id}", {
      method: "patch",
      params: { habit_id: habit.id },
      body: { title, cue: blankToNull(cue) },
    });
    // Only a target the person touched is set, from today.
    if (habit.measure !== "check_in" && targetTouched) {
      await apiFetch("/api/habits/{habit_id}/targets/{effective_from}", {
        method: "put",
        params: { habit_id: habit.id, effective_from: today },
        body: targetBody(direction, value, tolerance),
      });
    }
  }, onClose);
  return (
    <Sheet
      title={removing ? "Remove this habit?" : "Edit habit"}
      busy={save.isPending}
      error={save.error}
      submitLabel={saveLabel(removing ? "Remove habit" : "Save", save.isPending, save.error)}
      onSubmit={() => save.mutate()}
      onClose={removing ? () => setRemoving(false) : onClose}
      remove={removing ? undefined : { label: "Remove habit", onClick: () => setRemoving(true) }}
    >
      {removing ? (
        <p className="text-sm">It ends today. Earlier days and weeks still show it.</p>
      ) : (
        <>
          <HabitChart habitId={habit.id} units={units} />
          <Field label="Habit">
            {(fid) => (
              <input
                id={fid}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className={inputClass}
              />
            )}
          </Field>
          <Field label="Cue (optional)">
            {(fid) => (
              <input
                id={fid}
                value={cue}
                onChange={(e) => setCue(e.target.value)}
                className={inputClass}
              />
            )}
          </Field>
          {habit.measure !== "check_in" && (
            <>
              <TargetFields
                direction={direction}
                setDirection={touched(setDirection)}
                value={value}
                setValue={touched(setValue)}
                tolerance={tolerance}
                setTolerance={touched(setTolerance)}
              />
              <p className="text-xs text-muted">
                {habit.period === "week"
                  ? "A new target applies from today, so to this week. Earlier weeks keep theirs."
                  : "A new target applies from today. Earlier days keep theirs."}
              </p>
            </>
          )}
        </>
      )}
    </Sheet>
  );
}
