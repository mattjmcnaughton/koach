import { ruleFor, useRules } from "@/features/progression/rules";
import { Answer } from "./Answer";
import { RecordMarks } from "./RecordMarks";
import type { Habit, HabitNode, SystemNode, Target } from "./format";
import { habitLine } from "./format";
import {
  type HabitProgress,
  compactProgress,
  progressSentence,
  progressTone,
  recordLabel,
} from "./progress";
import { Icon } from "./ui";

export type ProgressOf = (habitId: string) => HabitProgress | undefined;

/**
 * A system inside its goal (design.md, System): its title and when-and-where
 * line, its progression rule for this season if it has one (SEA-9), then its
 * habits. Tap the heading to edit it.
 */
export function SystemBlock({
  node,
  today,
  progressOf,
  onEdit,
  onAddHabit,
  onEditHabit,
}: {
  node: SystemNode;
  today: string;
  progressOf: ProgressOf;
  onEdit: () => void;
  onAddHabit: () => void;
  onEditHabit: (habit: Habit, target: Target | null) => void;
}) {
  const { system } = node;
  const rule = ruleFor(useRules().data?.rules, { system_id: system.id });
  return (
    <section aria-label={system.title} className="overflow-hidden rounded-2xl bg-cream">
      <button
        type="button"
        onClick={onEdit}
        className="flex min-h-11 w-full items-start gap-2 px-3 pt-2.5 pb-2 text-left transition-colors [@media(hover:hover)]:hover:bg-cream-deep/60"
      >
        <span className="min-w-0 flex-1">
          <span className="sr-only">Edit system: </span>
          <span className="block text-sm font-semibold">{system.title}</span>
          {system.when_where && (
            <span className="block text-xs text-muted">{system.when_where}</span>
          )}
          {rule && (
            <span className="mt-1 block text-xs break-words whitespace-pre-line text-muted">
              Progression: {rule.text}
            </span>
          )}
        </span>
        <Icon name="edit" className="mt-0.5 size-4 text-faint" />
      </button>
      {node.habits.length > 0 ? (
        <ul className="divide-y divide-line-strong/50 border-t border-line-strong/50">
          {node.habits.map((habit) => (
            <HabitRow
              key={habit.habit.id}
              node={habit}
              today={today}
              progress={progressOf(habit.habit.id)}
              onEdit={() => onEditHabit(habit.habit, habit.target)}
            />
          ))}
        </ul>
      ) : (
        <button
          type="button"
          onClick={onAddHabit}
          className="flex min-h-11 w-full items-center gap-1.5 border-t border-line-strong/50 px-3 text-left text-sm font-semibold text-pine-strong transition-colors [@media(hover:hover)]:hover:bg-cream-deep/60"
        >
          <Icon name="plus" /> Add its first habit
        </button>
      )}
    </section>
  );
}

// A habit on Season (design.md, Habit): title and cue on the left, the compact
// number and recent record on the right. Tap to edit. The sentence is for
// screen readers; the marks carry their own words.
function HabitRow({
  node,
  today,
  progress,
  onEdit,
}: {
  node: HabitNode;
  today: string;
  progress: HabitProgress | undefined;
  onEdit: () => void;
}) {
  const { habit, target } = node;
  return (
    <li className="flex items-start gap-3 px-3 py-1.5">
      <button
        type="button"
        onClick={onEdit}
        className="flex min-h-11 min-w-0 flex-1 flex-col justify-center rounded-xl py-1 text-left"
      >
        <span className="text-sm">{habit.title}</span>
        <span className="text-xs text-muted">
          {habitLine(habit, target)}
          {habit.cue ? ` · ${habit.cue}` : ""}
        </span>
      </button>
      <span className="flex shrink-0 flex-col items-end gap-1 py-1.5">
        {/* On an off day a day habit reads Off, a check-in too (PLAN-9). */}
        {habit.measure === "check_in" && progress?.progress.state !== "off" ? (
          <Answer node={node} today={today} />
        ) : (
          progress && (
            <span
              className={`text-sm font-semibold tabular-nums ${progressTone(progress.progress)}`}
            >
              <span aria-hidden="true">{compactProgress(habit, progress.progress, target)}</span>
              <span className="sr-only">{progressSentence(habit, progress.progress, target)}</span>
            </span>
          )
        )}
        {progress && (
          <RecordMarks record={progress.record} label={recordLabel(habit, progress.record)} />
        )}
      </span>
    </li>
  );
}
