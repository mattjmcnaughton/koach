import type { Series } from "@/features/charts/series";
import { Icon, Sheet, secondaryButton } from "@/ui";
import type { ReactNode } from "react";
import { GoalChart } from "./GoalChart";
import { LinkChips, useServe } from "./Links";
import { RecordKey, RecordMarks } from "./RecordMarks";
import {
  type Exercise,
  type Goal,
  type SystemNode,
  type Units,
  goalCounts,
  goalThreshold,
  goalWhen,
} from "./format";
import {
  type GoalStatus,
  goalStat,
  goalStatusLine,
  goalStatusTone,
  weekMarks,
  weeksCaption,
  weeksLabel,
} from "./goalStatus";
import type { Served } from "./served";

export type GoalActions = {
  /** Open the goal: its sheet on a phone, the panel beside the list on a wide screen. */
  open: (goal: Goal) => void;
  editGoal: (goal: Goal) => void;
  addValue: (goal: Goal) => void;
  /** Add a system, already serving these goals. */
  addSystem: (goalIds: string[]) => void;
};

/** What every view of a goal reads: its status, chart and links. */
export type GoalView = {
  goal: Goal;
  /** The season's live systems, to link from. */
  systems: SystemNode["system"][];
  /** The season's live goals. */
  liveGoals: Set<string>;
  units: Units;
  exercises: Exercise[];
  status: GoalStatus | undefined;
  /** The goal's chart series (T87); undefined until read. */
  series: Series | undefined;
  /** Undefined until this week's sessions are read. */
  served: Served[] | undefined;
  /** The season's last day, where a chart's time axis ends. */
  until: string | undefined;
  actions: GoalActions;
};

// A removed goal still shows in earlier periods, but takes no new value.
const takesValues = (goal: Goal) => goal.reads === "goal_values" && goal.ended_on === null;

/** The lead number and its words, or a dash while the status loads or nothing is recorded. */
function Stat({ view, size }: { view: GoalView; size: "card" | "row" | "detail" }) {
  const { goal, status, units } = view;
  const stat = status ? goalStat(goal, status, units) : null;
  const tone = status ? goalStatusTone(status) : "text-faint";
  if (size === "row") {
    return (
      <p className="text-xs text-muted tabular-nums">
        <span className={`font-semibold ${stat?.value ? tone : "text-faint"}`}>
          {stat?.value ?? "—"}
        </span>{" "}
        {stat?.note}
      </p>
    );
  }
  return (
    <p className="mt-1 flex flex-wrap items-baseline gap-x-2 tabular-nums">
      <span
        className={`font-semibold tracking-tight ${size === "detail" ? "text-3xl" : "text-2xl"} ${
          stat?.value ? tone : "text-faint"
        }`}
      >
        {stat?.value ?? "—"}
      </span>{" "}
      {stat && <span className="text-sm text-muted">{stat.note}</span>}
    </p>
  );
}

function through(view: GoalView): string[] {
  return view.systems.filter((s) => s.goal_ids.includes(view.goal.id)).map((s) => s.title);
}

/**
 * A goal on Season's phone layout (mock 4): its title, the result as a lead
 * number with the gap left, its trend since it started (T87), and when and
 * through what. The whole card opens the goal; Add value stays its own button.
 */
export function GoalCard({ view }: { view: GoalView }) {
  const { goal, actions } = view;
  const names = through(view);
  return (
    <article
      aria-label={goal.title}
      className="relative rounded-3xl bg-card p-4 shadow-soft transition-[box-shadow,transform] duration-150 ease-out has-[button:active]:scale-[0.99] has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-pine [@media(hover:hover)]:hover:shadow-[0_0_0_1px_var(--color-line-strong)]"
    >
      <h3 className="font-display text-xl font-semibold">
        <button
          type="button"
          onClick={() => actions.open(goal)}
          className="text-left after:absolute after:inset-0 after:rounded-3xl after:content-[''] focus-visible:outline-none"
        >
          {goal.title}
        </button>
      </h3>
      <Stat view={view} size="card" />
      <div className="mt-3">
        <GoalChart view={view} compact />
      </div>
      <div className="mt-2 flex items-start gap-2">
        <p className="min-w-0 flex-1 py-1 text-xs text-muted">
          {goalWhen(goal)}
          {names.length > 0 && ` · through ${names.join(", ")}`}
        </p>
        {takesValues(goal) && (
          <button
            type="button"
            aria-label={`Add value for ${goal.title}`}
            onClick={() => actions.addValue(goal)}
            className="relative -my-2 -mr-2 inline-flex min-h-11 shrink-0 items-center gap-1 rounded-2xl px-2 text-xs font-semibold text-pine-strong [@media(hover:hover)]:hover:bg-pine-soft"
          >
            <Icon name="plus" className="size-3.5" /> Add value
          </button>
        )}
      </div>
    </article>
  );
}

/**
 * A goal in Season's wide list (mock 7): title and result on the left, its
 * small chart on the right. Choosing it shows it in the panel beside the list.
 */
export function GoalRow({ view, selected }: { view: GoalView; selected: boolean }) {
  const { goal, actions } = view;
  return (
    <article
      aria-label={goal.title}
      className={`relative grid grid-cols-[minmax(0,1fr)_10rem] items-center gap-4 rounded-2xl px-3 py-3.5 transition-[background-color,box-shadow] duration-150 has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-pine ${
        selected ? "bg-card shadow-soft" : "[@media(hover:hover)]:hover:bg-card/60"
      }`}
    >
      <div className="min-w-0">
        <h3 className="font-display text-lg font-semibold">
          <button
            type="button"
            aria-pressed={selected}
            onClick={() => actions.open(goal)}
            className="text-left after:absolute after:inset-0 after:rounded-2xl after:content-[''] focus-visible:outline-none"
          >
            {goal.title}
          </button>
        </h3>
        <Stat view={view} size="row" />
      </div>
      <GoalChart view={view} compact />
    </article>
  );
}

/**
 * Everything about one goal (mock 4's sheet, mock 7's panel): when it counts
 * from, who the person is becoming, the result and the threshold, its keep
 * weeks, the full chart, the systems it goes through, edited in place, the
 * sessions toward it this week, and Edit goal.
 */
export function GoalDetail({ view, heading }: { view: GoalView; heading?: ReactNode }) {
  const { goal, status, units, exercises, systems, liveGoals, served, actions } = view;
  const serve = useServe();
  const linked = new Set(systems.filter((s) => s.goal_ids.includes(goal.id)).map((s) => s.id));
  return (
    <section aria-label={goal.title} className="space-y-4">
      <div>
        <p className="text-xs text-muted">{goalCounts(goal)}</p>
        {heading}
        {goal.identity && (
          <p className="mt-0.5 font-display text-muted italic">
            <span className="sr-only">Identity: </span>
            {goal.identity}
          </p>
        )}
        <Stat view={view} size="detail" />
        {status && (
          <p className={`mt-1 text-xs font-semibold tabular-nums ${goalStatusTone(status)}`}>
            {goalStatusLine(goal, status, units)}
          </p>
        )}
        <p className="text-xs text-muted">{goalThreshold(goal, units, exercises)}</p>
        {status && status.weeks.length > 0 && (
          // A keep goal's weeks (design.md, Weekly marks): the habit record's
          // shapes, so a slipped week is a hollow ring, never a colour or a
          // count, with their key beside them (B7).
          <div className="mt-2 space-y-2">
            <p className="flex items-center gap-2 text-xs text-muted">
              <RecordMarks record={weekMarks(status)} label={weeksLabel(goal, status)} />
              <span aria-hidden="true">{weeksCaption(goal, status)}</span>
            </p>
            <RecordKey weeks />
          </div>
        )}
      </div>
      <GoalChart view={view} />
      {takesValues(goal) && (
        <button
          type="button"
          aria-label={`Add value for ${goal.title}`}
          onClick={() => actions.addValue(goal)}
          className={`${secondaryButton} w-full`}
        >
          <Icon name="plus" /> Add value
        </button>
      )}
      <div className="divide-y divide-line border-y border-line">
        <div className="pb-3">
          <LinkChips
            label="Through"
            name={goal.title}
            items={systems}
            linked={linked}
            // Every goal keeps a system; the server says so too (T71).
            guard={(systemId, on, shown) => {
              if (on) return null;
              if (shown.size === 1)
                return "Every goal needs at least one system. Link another first.";
              // Only live goals count: a system left serving only ended ones vanishes.
              const system = systems.find((s) => s.id === systemId);
              const alone = system?.goal_ids.every((g) => g === goal.id || !liveGoals.has(g));
              return alone
                ? `${system?.title} serves only this goal. Remove the system instead.`
                : null;
            }}
            save={(systemId, on) => serve(systemId, goal.id, on)}
            extra={
              <button
                type="button"
                onClick={() => actions.addSystem([goal.id])}
                className="inline-flex min-h-9 items-center gap-1 rounded-full px-2 text-xs font-semibold text-pine-strong tap-44"
              >
                <Icon name="plus" className="size-3.5" /> New system
              </button>
            }
          />
        </div>
        <ServedThisWeek served={served} />
        <button
          type="button"
          aria-label={`Edit goal ${goal.title}`}
          onClick={() => actions.editGoal(goal)}
          className="flex min-h-12 w-full items-center gap-2 text-left text-sm font-semibold transition-colors [@media(hover:hover)]:hover:text-pine-strong"
        >
          <span className="flex-1">Edit goal</span>
          <Icon name="right" className="size-4 text-faint" />
        </button>
      </div>
    </section>
  );
}

/** The goal in a sheet, on a phone or wherever the panel has no room. */
export function GoalSheet({ view, onClose }: { view: GoalView; onClose: () => void }) {
  return (
    <Sheet
      title={view.goal.title}
      busy={false}
      error={null}
      submitLabel="Close"
      onSubmit={onClose}
      onClose={onClose}
      closeOnly
    >
      <GoalDetail view={view} />
    </Sheet>
  );
}

// The sessions toward the goal this week, a target where it was the focus. It shows
// only once there is one: an empty week is no news (A6).
function ServedThisWeek({ served }: { served: Served[] | undefined }) {
  if (!served?.length) return null;
  return (
    <div className="flex gap-3 py-3 text-xs">
      <span className="shrink-0 text-muted">This week</span>
      <ul className="min-w-0 space-y-0.5" aria-label="Sessions this week">
        {served.map((s) => (
          <li key={s.id} className="tabular-nums">
            <span className="font-semibold">{s.day}</span> · {s.what}
            {s.focus && (
              <span className="ml-1 inline-flex align-[-3px] text-pine-strong">
                <Icon name="target" />
                <span className="sr-only">(focus)</span>
              </span>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
