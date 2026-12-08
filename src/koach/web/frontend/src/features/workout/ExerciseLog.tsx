import type { Goal } from "@/features/season/format";
import { FormCues } from "@/features/training/FormCues";
import type { Exercise, Units } from "@/features/training/training";
import { Icon, card, ghostButton } from "@/ui";
import { useState } from "react";
import { ExerciseHistory } from "./ExerciseHistory";
import {
  type Block,
  type Draft,
  type Row,
  differs,
  lastSet,
  recorded,
  roundLoad,
  setShort,
  shown,
} from "./live";

/** What the card does to one of its rows; the screen owns the saves. */
export type RowActions = {
  tick: (row: Row, before: Row | undefined) => void;
  flip: (row: Row) => void;
  draft: (row: Row, change: Partial<Draft>) => void;
  /** A ticked row's typed values save when its field is left. */
  resave: (row: Row, before: Row | undefined) => void;
  add: (exerciseId: string, warmUp: boolean) => void;
};

/**
 * One exercise of the live workout as a logbook table (option A): a row per
 * set, warm-ups first as W1, W2, each beside what was done last time, every
 * row's load and reps typed in place, done or not. Cues opens its form cues
 * above the table. History opens its chart and recent sessions: above the
 * table on a phone, beside it on a wide screen.
 */
export function ExerciseLog({
  block,
  exercise,
  units,
  goal,
  progress,
  drafts,
  asking,
  failed,
  actions,
}: {
  block: Block;
  exercise: Exercise | undefined;
  units: Units;
  goal: Goal | null;
  progress: { best: string; gap: string } | null;
  drafts: Map<string, Draft>;
  /** "<row id>:amount" or ":load" when a tick needs a value typed first. */
  asking: string | null;
  failed: Set<string>;
  actions: RowActions;
}) {
  const [open, setOpen] = useState(false);
  const [cuesOpen, setCuesOpen] = useState(false);
  const name = exercise?.name ?? "Exercise";
  const measured = exercise?.measured_by ?? "reps";
  const loads = measured === "reps";
  const loadHead =
    exercise?.load_convention === "bodyweight_plus"
      ? `+${exercise.unit}`
      : (exercise?.unit ?? "kg");
  const amountHead =
    measured === "time"
      ? "Time"
      : measured === "distance"
        ? units === "us"
          ? "mi"
          : "km"
        : "Reps";
  const label = (row: Row) => `${name} ${row.warmUp ? `warm-up ${row.nth}` : `set ${row.label}`}`;
  const askedRow = block.rows.find((r) => asking?.startsWith(`${r.id}:`));
  const asked = askedRow && asking ? asking.slice(askedRow.id.length + 1) : null;
  const askedPlan =
    askedRow &&
    shown(askedRow, block.rows[block.rows.indexOf(askedRow) - 1], exercise, units, block.last);
  return (
    <section aria-label={name} className={`${card} space-y-2 px-3 pt-3.5 pb-2`}>
      {/* A long name keeps its line; the buttons then wrap below it, right-aligned. */}
      <div className="flex flex-wrap items-center justify-between gap-x-2 px-1">
        <h2 className="min-w-0 font-display text-xl font-medium">{name}</h2>
        {exercise && (
          <div className="-mr-1.5 ml-auto flex shrink-0">
            <button
              type="button"
              aria-expanded={cuesOpen}
              aria-label={`${name} form cues`}
              onClick={() => setCuesOpen(!cuesOpen)}
              className={ghostButton}
            >
              Cues
              <Icon name={cuesOpen ? "minus" : "right"} />
            </button>
            <button
              type="button"
              aria-expanded={open}
              onClick={() => setOpen(!open)}
              className={ghostButton}
            >
              History
              <Icon name={open ? "minus" : "right"} />
            </button>
          </div>
        )}
      </div>
      {cuesOpen && exercise && (
        <div className="rounded-2xl bg-cream px-3 py-2.5">
          <FormCues exercise={exercise} />
        </div>
      )}
      {goal && progress && (
        <p className="flex flex-wrap items-center gap-x-1.5 rounded-2xl bg-pine-soft px-3 py-2 text-sm text-pine-strong">
          <Icon name="target" />
          <span className="font-semibold">{goal.title}</span>
          <span className="ml-auto text-xs whitespace-nowrap text-ink tabular-nums">
            best {progress.best} · {progress.gap}
          </span>
        </p>
      )}
      <div
        className={
          open
            ? "space-y-2 wide:grid wide:grid-cols-2 wide:items-start wide:gap-4 wide:space-y-0"
            : ""
        }
      >
        {open && exercise && (
          <div className="wide:order-2">
            <ExerciseHistory exercise={exercise} goal={goal} units={units} />
          </div>
        )}
        <table
          aria-label={`${name} sets`}
          className="w-full table-fixed border-separate border-spacing-y-1"
        >
          <thead>
            <tr className="text-left text-xs text-muted">
              <th scope="col" className="w-12 font-medium">
                Set
              </th>
              <th scope="col" className="font-medium">
                Last
              </th>
              {loads && (
                <th scope="col" className="w-[4.5rem] text-center font-medium">
                  {loadHead}
                </th>
              )}
              <th scope="col" className={`${loads ? "w-14" : "w-24"} text-center font-medium`}>
                {amountHead}
              </th>
              <th scope="col" className="w-11">
                <span className="sr-only">Done</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {block.rows.map((row, i) => {
              const before = block.rows[i - 1];
              const plan = shown(row, before, exercise, units, block.last);
              const done = row.set ? recorded(row.set, exercise, units, row.target) : null;
              const draft = drafts.get(row.id);
              const load = draft?.load ?? done?.load ?? "";
              const amount = draft?.amount ?? done?.amount ?? "";
              const then = lastSet(block.last, row);
              const tint = row.set ? "bg-pine-soft/50" : "";
              const cell = `${tint} first:rounded-l-2xl last:rounded-r-2xl`;
              const input = (field: "load" | "amount", value: string, placeholder: string) => {
                const off =
                  !!row.set &&
                  (field === "load"
                    ? differs(value, plan.load, false)
                    : differs(value, plan.amount, plan.range));
                const askedHere = asking === `${row.id}:${field}`;
                return (
                  <input
                    id={`${row.id}-${field}`}
                    aria-label={`${label(row)} ${field === "load" ? "load" : amountHead.toLowerCase()}`}
                    inputMode={field === "amount" && measured === "reps" ? "numeric" : "decimal"}
                    value={value}
                    placeholder={placeholder}
                    onChange={(e) => actions.draft(row, { [field]: e.target.value })}
                    onBlur={() => actions.resave(row, before)}
                    className={`h-11 w-full min-w-0 rounded-xl border px-1 text-center text-base font-semibold tabular-nums outline-none placeholder:font-normal placeholder:text-faint focus:border-edge focus:bg-card ${
                      askedHere
                        ? "border-honey bg-honey-soft"
                        : row.set
                          ? "border-transparent bg-transparent"
                          : "border-transparent bg-cream-deep"
                    } ${off ? "text-honey" : "text-ink"}`}
                  />
                );
              };
              return (
                <tr key={row.id} className={row.warmUp ? "text-muted" : ""}>
                  <td className={`${cell} py-0.5 pl-0.5`}>
                    <button
                      type="button"
                      onClick={() => actions.flip(row)}
                      aria-label={`${label(row)}: make it a ${row.warmUp ? "working set" : "warm-up"}`}
                      title={
                        row.warmUp
                          ? "Warm-up · tap to make it a working set"
                          : "Working set · tap to make it a warm-up"
                      }
                      className={`tap-44 inline-grid h-8 min-w-8 place-items-center rounded-xl px-1.5 text-sm font-semibold tabular-nums ${
                        row.warmUp ? "bg-sage-soft text-sage" : "bg-cream-deep text-ink"
                      }`}
                    >
                      {row.label}
                    </button>
                  </td>
                  <td
                    className={`${cell} truncate text-sm tabular-nums ${row.warmUp ? "text-faint" : "text-muted"}`}
                  >
                    {then ? setShort(then, exercise, units) : "–"}
                  </td>
                  {loads && (
                    <td className={cell}>{input("load", load, roundLoad(plan.load) || "–")}</td>
                  )}
                  <td className={`${cell} px-1`}>
                    {input("amount", amount, plan.range ? plan.amount : plan.amount || "–")}
                  </td>
                  <td className={`${cell} pr-0.5 text-right`}>
                    <button
                      type="button"
                      aria-pressed={!!row.set}
                      aria-label={`${row.set ? "Untick" : "Tick"} ${label(row)}`}
                      onClick={() => actions.tick(row, before)}
                      className="grid size-11 place-items-center"
                    >
                      <span
                        className={`grid size-8 place-items-center rounded-full ${
                          row.set
                            ? row.warmUp
                              ? "bg-sage text-on-pine"
                              : "bg-pine text-on-pine"
                            : "border-[1.5px] border-line-strong text-transparent"
                        }`}
                      >
                        <Icon name="check" className="size-4" />
                      </span>
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {asked === "amount" && askedPlan && (
        <p className="px-1 text-sm font-semibold text-honey">
          {askedPlan.range
            ? `The plan says ${askedPlan.amount}: how many did you do?`
            : "Type what you did first."}
        </p>
      )}
      {asked === "load" && (
        <p className="px-1 text-sm font-semibold text-honey">Type the load as a number.</p>
      )}
      {block.rows
        .filter((r) => failed.has(r.id))
        .map((r) => (
          <p key={r.id} role="alert" className="px-1 text-xs font-semibold text-danger">
            {label(r)} not saved. Try again.
          </p>
        ))}
      <div className="flex gap-1">
        <button
          type="button"
          onClick={() => actions.add(block.exerciseId, true)}
          className={`${ghostButton} -ml-2.5`}
        >
          <Icon name="plus" /> Warm-up
        </button>
        <button
          type="button"
          onClick={() => actions.add(block.exerciseId, false)}
          className={ghostButton}
        >
          <Icon name="plus" /> Set
        </button>
      </div>
    </section>
  );
}
