import { streakText } from "@/features/charts/series";
import { ruleFor, useRules } from "@/features/progression/rules";
import { apiFetch } from "@/lib/api";
import { Icon, failureText } from "@/ui";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Answer } from "./Answer";
import { PRESETS, presetHabit } from "./HabitSheets";
import { LinkChips, useServe } from "./Links";
import { RecordKey, RecordMarks } from "./RecordMarks";
import type { Habit, HabitNode, SystemNode, Target } from "./format";
import { habitLine } from "./format";
import {
  type HabitProgress,
  compactProgress,
  progressSentence,
  progressTone,
  recordLabel,
} from "./progress";

export type ProgressOf = (habitId: string) => HabitProgress | undefined;

type Goal = { id: string; title: string };

/**
 * A system on Season (mock 4), a peer of the goals: a ruled row with its title,
 * its when-and-where line and how many habits it holds. It opens in place to
 * its progression rule (SEA-9), the goals it is toward, edited in place, its
 * habits, whose home it is, and the key to their marks.
 */
export function SystemRow({
  node,
  goals,
  today,
  progressOf,
  onEdit,
  onAddHabit,
  onEditHabit,
}: {
  node: SystemNode;
  /** The season's live goals, to link to. */
  goals: Goal[];
  today: string;
  progressOf: ProgressOf;
  onEdit: () => void;
  onAddHabit: () => void;
  onEditHabit: (habit: Habit, target: Target | null) => void;
}) {
  const { system } = node;
  // A system with no habits yet starts open, at its one-tap first habits.
  const [open, setOpen] = useState(() => node.habits.length === 0);
  const rule = ruleFor(useRules().data?.rules, { system_id: system.id });
  const serve = useServe();
  // Ended goals it served stay linked; only live ones are shown and changed.
  const live = new Set(goals.map((g) => g.id));
  const linked = new Set(system.goal_ids.filter((id) => live.has(id)));
  const count = `${node.habits.length} habit${node.habits.length === 1 ? "" : "s"}`;
  const panel = `system-${system.id}`;
  return (
    <li aria-label={system.title}>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={panel}
        onClick={() => setOpen(!open)}
        className="flex min-h-14 w-full items-center gap-3 py-2.5 text-left transition-colors [@media(hover:hover)]:hover:text-pine-strong"
      >
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-semibold">{system.title}</span>
          <span className="block text-xs text-muted">
            {system.when_where ? `${system.when_where} · ${count}` : count}
          </span>
        </span>
        <Icon
          name="right"
          className={`size-4 text-faint transition-transform duration-200 ease-out ${open ? "rotate-90" : ""}`}
        />
      </button>
      <div
        id={panel}
        className={`grid transition-[grid-template-rows] duration-200 ease-out motion-reduce:transition-none ${
          open ? "grid-rows-[1fr]" : "grid-rows-[0fr]"
        }`}
      >
        <div className="min-h-0 overflow-hidden" inert={!open}>
          <div className="pb-3">
            {rule && (
              <p className="text-xs break-words whitespace-pre-line text-muted">
                Progression: {rule.text}
              </p>
            )}
            <LinkChips
              label="Toward"
              name={system.title}
              items={goals}
              linked={linked}
              guard={(_, on, shown) =>
                !on && shown.size === 1
                  ? "A system serves at least one goal. Remove the system instead."
                  : null
              }
              save={(goalId, on) => serve(system.id, goalId, on)}
            />
            <div className="mt-2 overflow-hidden rounded-3xl bg-card shadow-soft">
              {node.habits.length > 0 && (
                <ul aria-label={`Habits of ${system.title}`} className="divide-y divide-line">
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
              )}
              {node.habits.length === 0 && <QuickHabits systemId={system.id} />}
              <div className="flex border-t border-line">
                <button
                  type="button"
                  onClick={onAddHabit}
                  aria-label={`Add habit to ${system.title}`}
                  className="flex min-h-11 flex-1 items-center gap-1.5 px-4 text-left text-sm font-semibold text-pine-strong transition-colors [@media(hover:hover)]:hover:bg-pine-soft"
                >
                  <Icon name="plus" />{" "}
                  {node.habits.length > 0 ? "Add habit" : "Add its first habit"}
                </button>
                <button
                  type="button"
                  onClick={onEdit}
                  aria-label={`Edit system: ${system.title}`}
                  className="flex min-h-11 items-center gap-1.5 px-4 text-sm font-semibold text-muted transition-colors [@media(hover:hover)]:hover:bg-cream-deep [@media(hover:hover)]:hover:text-ink"
                >
                  <Icon name="edit" /> Edit system
                </button>
              </div>
            </div>
            {node.habits.some((h) => progressOf(h.habit.id)) && (
              <div className="mt-2">
                <RecordKey weeks={false} />
              </div>
            )}
          </div>
        </div>
      </div>
    </li>
  );
}

// A new system's first habit in one tap (T75): a common habit added at once,
// its ID chosen on the tap so a retry adds it once (constitution 3.4).
function QuickHabits({ systemId }: { systemId: string }) {
  const queryClient = useQueryClient();
  const [ids] = useState(() => PRESETS.map(() => crypto.randomUUID()));
  const add = useMutation({
    mutationFn: async (index: number) => {
      await apiFetch("/api/habits", {
        method: "post",
        body: presetHabit(PRESETS[index], ids[index], systemId),
      });
      await queryClient.invalidateQueries({ queryKey: ["season"] });
    },
  });
  return (
    <div className="px-4 py-2">
      <p className="text-xs text-muted">Add in one tap</p>
      <div className="mt-1 flex flex-wrap gap-1.5">
        {PRESETS.map((preset, index) => {
          const adding = add.isPending && add.variables === index;
          return (
            <button
              key={preset.title}
              type="button"
              disabled={add.isPending}
              onClick={() => add.mutate(index)}
              className="inline-flex min-h-9 items-center gap-1 rounded-full bg-cream-deep px-3 text-xs font-semibold text-ink transition-[background-color,border-color,transform] duration-150 tap-44 active:scale-95 disabled:opacity-60 [@media(hover:hover)]:hover:bg-line"
            >
              <Icon name="plus" className="size-3.5" />
              {adding ? `Adding ${preset.title}…` : preset.title}
            </button>
          );
        })}
      </div>
      {add.isError && (
        <p role="alert" className="mt-2 rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
          {failureText(add.error)}{" "}
          <button
            type="button"
            onClick={() => add.mutate(add.variables ?? 0)}
            className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
          >
            Try again
          </button>
        </p>
      )}
    </div>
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
    <li className="flex items-start gap-3 px-4 py-1.5">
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
        {/* The streak skips off days; a break is just the new count (T87). */}
        {progress?.streak != null && progress.streak > 0 && (
          <span className="text-2xs text-muted tabular-nums">
            {streakText({ streak: progress.streak, habit_period: habit.period })}
          </span>
        )}
      </span>
    </li>
  );
}
