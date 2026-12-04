import type { Exercise, Units } from "@/features/training/training";
import { Icon, card, ghostButton, primaryButton, secondaryButton } from "@/ui";
import type { ReactNode } from "react";
import {
  type Draft,
  type Item,
  type Row,
  type Shown,
  amountUnit,
  lastText,
  roundLoad,
  shown,
} from "./live";

/** A number one step up or down from what's typed, else from the pre-filled value; never below 0. */
function step(text: string, fallback: string, by: number): string {
  const n = Number(text || fallback || 0);
  if (!Number.isFinite(n)) return text;
  return String(Math.max(0, Math.round((n + by) * 100) / 100));
}

/** One value of a set, with − and + inside its field when it can be stepped. */
function Stepper({
  id,
  head,
  hint,
  label,
  value,
  placeholder,
  by,
  mode,
  asking,
  onChange,
  onStep,
  onBlur,
}: {
  id: string;
  head: string;
  hint: string;
  label: string;
  value: string;
  placeholder: string;
  /** The step for − and +; none for a value that can't be stepped. */
  by: number | null;
  mode: "decimal" | "numeric";
  asking: boolean;
  onChange: (value: string) => void;
  onStep: (value: string) => void;
  onBlur?: () => void;
}) {
  const button = (sign: -1 | 1) =>
    by != null && (
      <button
        type="button"
        aria-label={`${sign < 0 ? "Less" : "More"} ${label} ${head.toLowerCase()}`}
        onClick={() => onStep(step(value, placeholder, sign * by))}
        className={`grid h-12 w-10 shrink-0 place-items-center text-muted active:bg-line ${sign < 0 ? "rounded-l-2xl" : "rounded-r-2xl"}`}
      >
        <Icon name={sign < 0 ? "minus" : "plus"} className="size-5" />
      </button>
    );
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-sm text-muted">
        {head}
        {hint}
      </label>
      <div
        className={`flex h-12 items-center rounded-2xl border bg-cream-deep transition-colors duration-150 focus-within:border-edge focus-within:bg-card ${asking ? "border-honey bg-honey-soft" : "border-transparent"}`}
      >
        {button(-1)}
        <input
          id={id}
          aria-label={`${label} ${head.toLowerCase()}`}
          inputMode={mode}
          placeholder={placeholder}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onBlur={onBlur}
          className={`h-full w-full min-w-0 bg-transparent text-center text-xl font-semibold tabular-nums text-ink outline-none placeholder:text-faint ${by == null ? "px-3" : ""}`}
        />
        {button(1)}
      </div>
    </div>
  );
}

/**
 * Load and amount for one set. `onStep` gets a − or + (a done set saves it at
 * once); `onChange` gets typing, which a done set saves when the field is left.
 */
export function SetFields({
  row,
  label,
  exercise,
  units,
  plan,
  load,
  amount,
  asking,
  onChange,
  onStep = onChange,
  onBlur,
}: {
  row: Row;
  label: string;
  exercise: Exercise | undefined;
  units: Units;
  plan: Shown;
  load: string;
  amount: string;
  asking: string | null;
  onChange: (change: Partial<Draft>) => void;
  onStep?: (change: Partial<Draft>) => void;
  onBlur?: () => void;
}) {
  const measured = exercise?.measured_by ?? "reps";
  const loads = measured === "reps";
  const unit = amountUnit(exercise, units);
  const amountHead = measured === "time" ? "Time" : measured === "distance" ? "Distance" : "Reps";
  return (
    <div className={`grid gap-3 ${loads ? "grid-cols-1 min-[380px]:grid-cols-2" : "grid-cols-1"}`}>
      {loads && (
        <Stepper
          id={`${row.id}-load`}
          head="Load"
          hint={` · ${exercise?.unit ?? "kg"}`}
          label={label}
          value={load}
          placeholder={roundLoad(plan.load)}
          by={exercise?.unit === "lb" ? 5 : 2.5}
          mode="decimal"
          asking={asking === "load"}
          onChange={(value) => onChange({ load: value })}
          onStep={(value) => onStep({ load: value })}
          onBlur={onBlur}
        />
      )}
      <Stepper
        id={`${row.id}-amount`}
        head={amountHead}
        hint={`${unit ? ` · ${unit}` : ""}${plan.range ? ` · aim ${plan.amount}` : ""}`}
        label={label}
        value={amount}
        placeholder={plan.range ? "" : plan.amount}
        by={measured === "reps" ? 1 : null}
        mode={measured === "reps" ? "numeric" : "decimal"}
        asking={asking === "amount"}
        onChange={(value) => onChange({ amount: value })}
        onStep={(value) => onStep({ amount: value })}
        onBlur={onBlur}
      />
    </div>
  );
}

/** The next set, the largest thing on screen (B5, mock 5). */
export function NextSet({
  item,
  resting,
  label,
  name,
  exercise,
  units,
  draft,
  asking,
  onChange,
  onRecord,
  onAddSet,
  children,
}: {
  item: Item;
  resting: boolean;
  label: string;
  name: string;
  exercise: Exercise | undefined;
  units: Units;
  draft: Draft | undefined;
  asking: string | null;
  onChange: (change: Partial<Draft>) => void;
  onRecord: () => void;
  onAddSet: () => void;
  children: ReactNode;
}) {
  const { row, before, block } = item;
  const plan = shown(row, before, exercise, units);
  const working = block.rows.filter((r) => r.label !== "W").length;
  const last = lastText(block.last, row.number, exercise, units);
  const where = row.label === "W" ? "Warm-up" : `Set ${row.label} of ${working}`;
  return (
    <article id="next-set" aria-label={`Next: ${label}`} className={`${card} space-y-4 p-[18px]`}>
      <div>
        <p className="text-sm text-muted">
          {resting ? `Up next · ${where.toLowerCase()}` : where}
          {last !== "–" ? ` · last time ${last}` : ""}
        </p>
        <h2 className="font-display text-title font-medium">{name}</h2>
      </div>
      <SetFields
        row={row}
        label={label}
        exercise={exercise}
        units={units}
        plan={plan}
        load={draft?.load ?? ""}
        amount={draft?.amount ?? ""}
        asking={asking}
        onChange={onChange}
      />
      {asking === "amount" && (
        <p className="text-sm font-semibold text-honey">
          {plan.range
            ? `The plan says ${plan.amount}: how many did you do?`
            : "Type what you did first."}
        </p>
      )}
      {asking === "load" && (
        <p className="text-sm font-semibold text-honey">Type the load as a number.</p>
      )}
      {children}
      <button
        type="button"
        onClick={onRecord}
        className={`${resting ? secondaryButton : primaryButton} min-h-[3.25rem] w-full text-base`}
      >
        {resting ? "Record set early" : "Record set"}
      </button>
      <button type="button" onClick={onAddSet} className={`${ghostButton} -ml-2.5`}>
        <Icon name="plus" /> Add a set
      </button>
    </article>
  );
}
