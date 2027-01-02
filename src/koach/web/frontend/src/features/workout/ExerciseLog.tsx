import type { Goal } from "@/features/season/format";
import { shortDate } from "@/features/season/format";
import { FormCues } from "@/features/training/FormCues";
import { type Exercise, type Units, amountBy, carriesLoad } from "@/features/training/training";
import { Icon, card, ghostButton, inputClass } from "@/ui";
import { useEffect, useState } from "react";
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
  /** Takes the row out of today's session, with Undo. */
  remove: (row: Row) => void;
  /** Takes the whole exercise out of today's session (never the plan), with Undo. */
  removeExercise: (block: Block) => void;
  /** Saves the person's note on the exercise today; blank clears it. */
  note: (exerciseId: string, text: string) => void;
};

/** A small menu under its button; a tap outside or Escape closes it. */
function Menu({
  label,
  onClose,
  items,
  align = "left",
}: {
  label: string;
  onClose: () => void;
  items: { text: string; danger?: boolean; onClick: () => void }[];
  align?: "left" | "right";
}) {
  return (
    <>
      <button
        type="button"
        tabIndex={-1}
        aria-hidden="true"
        onClick={onClose}
        className="fixed inset-0 z-20 cursor-default"
      />
      <div
        role="menu"
        aria-label={label}
        onKeyDown={(e) => e.key === "Escape" && onClose()}
        className={`absolute top-full z-30 mt-1 min-w-48 rounded-2xl bg-card py-1 text-left shadow-pop ${align === "left" ? "left-0" : "right-0"}`}
      >
        {items.map((item) => (
          <button
            key={item.text}
            type="button"
            role="menuitem"
            onClick={() => {
              onClose();
              item.onClick();
            }}
            className={`flex min-h-11 w-full items-center px-4 text-sm font-semibold whitespace-nowrap active:bg-cream-deep [@media(hover:hover)]:hover:bg-cream-deep ${item.danger ? "text-danger" : "text-ink"}`}
          >
            {item.text}
          </button>
        ))}
      </div>
    </>
  );
}

/**
 * One exercise of the live workout as a logbook table (option A): a row per
 * set, warm-ups first as W1, W2, each beside what was done last time, every
 * row's load and reps typed in place, done or not. Cues opens its form cues
 * above the table. History opens its chart and recent sessions: above the
 * table on a phone, beside it on a wide screen. Last time's note sits above
 * the table; today's is typed below it and saves when its field is left.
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
  note,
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
  /** Today's note on the exercise, as the server has it. */
  note: string;
}) {
  const [open, setOpen] = useState(false);
  const [cuesOpen, setCuesOpen] = useState(false);
  const [noting, setNoting] = useState(false);
  // The row whose menu is open, or "exercise" for the header's.
  const [menu, setMenu] = useState<string | null>(null);
  const name = exercise?.name ?? "Exercise";
  const measured = amountBy(exercise);
  // A carry or ruck takes a load too: a ruck is its pack weight and minutes.
  const loads = carriesLoad(exercise);
  const loadHead =
    exercise?.load_convention === "bodyweight_plus"
      ? `+${exercise.unit}`
      : (exercise?.unit ?? "kg");
  const amountHead =
    measured === "minutes"
      ? "Min"
      : measured === "time"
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
        <div className="-mr-1.5 ml-auto flex shrink-0 items-center">
          {exercise && (
            <>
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
            </>
          )}
          <div className="relative">
            <button
              type="button"
              aria-haspopup="menu"
              aria-expanded={menu === "exercise"}
              aria-label={`More for ${name}`}
              onClick={() => setMenu(menu === "exercise" ? null : "exercise")}
              className="grid size-10 place-items-center rounded-full text-muted active:bg-cream-deep [@media(hover:hover)]:hover:bg-cream-deep"
            >
              <Icon name="more" className="size-5" />
            </button>
            {menu === "exercise" && (
              <Menu
                label={name}
                align="right"
                onClose={() => setMenu(null)}
                items={[
                  {
                    text: "Remove from today",
                    danger: true,
                    onClick: () => actions.removeExercise(block),
                  },
                ]}
              />
            )}
          </div>
        </div>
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
      {block.last?.note && (
        <p className="rounded-2xl bg-cream px-3 py-2 text-sm text-ink">
          <span className="block text-xs font-semibold text-muted">
            Your note last time · {shortDate(block.last.local_date)}
          </span>
          <span className="break-words whitespace-pre-line">{block.last.note}</span>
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
                  <td className={`${cell} relative py-0.5 pl-0.5`}>
                    <button
                      type="button"
                      aria-haspopup="menu"
                      aria-expanded={menu === row.id}
                      onClick={() => setMenu(menu === row.id ? null : row.id)}
                      aria-label={`${label(row)}: options`}
                      className={`tap-44 inline-grid h-8 min-w-8 place-items-center rounded-xl px-1.5 text-sm font-semibold tabular-nums ${
                        row.warmUp ? "bg-sage-soft text-sage" : "bg-cream-deep text-ink"
                      }`}
                    >
                      {row.label}
                    </button>
                    {menu === row.id && (
                      <Menu
                        label={label(row)}
                        onClose={() => setMenu(null)}
                        items={[
                          {
                            text: row.warmUp ? "Make it a working set" : "Make it a warm-up",
                            onClick: () => actions.flip(row),
                          },
                          { text: "Delete set", danger: true, onClick: () => actions.remove(row) },
                        ]}
                      />
                    )}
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
      {(noting || note) && (
        <NoteField
          name={name}
          saved={note}
          fresh={noting && !note}
          failed={failed.has(`note:${block.exerciseId}`)}
          onSave={(text) => actions.note(block.exerciseId, text)}
          onEmpty={() => setNoting(false)}
        />
      )}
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
        {!noting && !note && (
          <button type="button" onClick={() => setNoting(true)} className={ghostButton}>
            <Icon name="plus" /> Note
          </button>
        )}
      </div>
    </section>
  );
}

/** Today's note on an exercise: saves when its field is left, if it changed. */
function NoteField({
  name,
  saved,
  fresh,
  failed,
  onSave,
  onEmpty,
}: {
  name: string;
  saved: string;
  /** Just opened by + Note: it takes the focus. */
  fresh: boolean;
  failed: boolean;
  onSave: (text: string) => void;
  onEmpty: () => void;
}) {
  const [text, setText] = useState(saved);
  // A note saved elsewhere (another device) shows here once read.
  useEffect(() => setText(saved), [saved]);
  return (
    <div className="space-y-1 px-1">
      <textarea
        aria-label={`${name} note`}
        rows={2}
        maxLength={4000}
        // biome-ignore lint/a11y/noAutofocus: opened by its own button, to type at once
        autoFocus={fresh}
        value={text}
        placeholder="Note: how it felt, what to change next time"
        onChange={(event) => setText(event.target.value)}
        onBlur={() => {
          if (text.trim() !== saved) onSave(text);
          if (!text.trim()) onEmpty();
        }}
        className={`${inputClass} py-2`}
      />
      {failed && (
        <p role="alert" className="text-xs font-semibold text-danger">
          {name} note not saved. Try again.
        </p>
      )}
    </div>
  );
}
