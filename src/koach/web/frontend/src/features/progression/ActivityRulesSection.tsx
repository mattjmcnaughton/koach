import {
  FailureNote,
  Field,
  FoodDialog,
  dangerButton,
  inputClass,
} from "@/features/food/FoodDialog";
import { ACTIVITIES, type ActivityType, activityLabel } from "@/features/training/training";
import { ApiError } from "@/lib/api";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { MAX_RULE, type Rule, ruleFor, rulesKey, useRules, writeRule } from "./rules";

// Progression rules by activity type in You (UI-8, TRN-9): kept across seasons.
// A rule on a system or a template's exercise comes first; those are set where
// they live, on Season and in the workout editor.
export function ActivityRulesSection() {
  const rules = useRules();
  const [open, setOpen] = useState<ActivityType | "new" | null>(null);
  const byActivity = (rules.data?.rules ?? []).filter((r) => r.scope.kind === "activity_type");
  const free = ACTIVITIES.filter((a) => !byActivity.some((r) => r.scope.activity_type === a.id));
  return (
    <section aria-labelledby="rules-title" className="rounded-3xl bg-card p-4 shadow-soft">
      <div className="flex items-center justify-between gap-2">
        <h2 id="rules-title" className="font-display text-lg font-semibold">
          Progression rules
        </h2>
        {rules.data && free.length > 0 && (
          <button
            type="button"
            onClick={() => setOpen("new")}
            className="-mr-2 inline-flex min-h-11 items-center gap-1 rounded-2xl px-3 text-sm font-semibold text-pine-strong [@media(hover:hover)]:hover:bg-pine-soft"
          >
            <span aria-hidden="true">+</span> Add rule
          </button>
        )}
      </div>
      {rules.isError ? (
        <div role="alert" className="mt-2 rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
          <p>Koach couldn't load your progression rules.</p>
          <button
            type="button"
            onClick={() => rules.refetch()}
            className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
          >
            Load again
          </button>
        </div>
      ) : !rules.data ? (
        <p className="mt-1 text-sm text-muted">Loading progression rules…</p>
      ) : byActivity.length === 0 ? (
        <p className="mt-1 text-sm text-muted">
          None yet. Koach follows a rule for an activity in every season.
        </p>
      ) : (
        <ul aria-label="Rules by activity" className="-mx-2 mt-1">
          {byActivity.map((rule) => (
            <li key={rule.id}>
              <button
                type="button"
                onClick={() => rule.scope.activity_type && setOpen(rule.scope.activity_type)}
                className="flex min-h-11 w-full items-start gap-3 rounded-2xl p-2 text-left transition-colors [@media(hover:hover)]:hover:bg-cream"
              >
                <span className="min-w-0 flex-1">
                  <span className="block text-sm font-semibold">
                    <span className="sr-only">Edit the rule for </span>
                    {activityLabel(rule.scope.activity_type ?? "other")}
                  </span>
                  <span className="block text-xs break-words whitespace-pre-line text-muted">
                    {rule.text}
                  </span>
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {open && rules.data && (
        <ActivityRuleSheet
          key={open}
          activity={open === "new" ? undefined : open}
          choices={open === "new" ? free.map((a) => a.id) : [open]}
          rules={rules.data.rules}
          onClose={() => setOpen(null)}
        />
      )}
    </section>
  );
}

function ActivityRuleSheet({
  activity: initial,
  choices,
  rules,
  onClose,
}: {
  activity?: ActivityType;
  choices: ActivityType[];
  rules: Rule[];
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const [activity, setActivity] = useState<ActivityType>(initial ?? choices[0] ?? "strength");
  const existing = ruleFor(rules, { activity_type: activity });
  // Chosen when the sheet opens, so saving again after a lost answer sets one rule.
  const [id] = useState(() => crypto.randomUUID());
  const [text, setText] = useState(existing?.text ?? "");
  const [problem, setProblem] = useState<string | null>(null);
  const done = async () => {
    await queryClient.invalidateQueries({ queryKey: rulesKey });
    onClose();
  };
  const save = useMutation({
    mutationFn: (words: string) => writeRule(existing, { activity_type: activity }, words, id),
    onSuccess: done,
  });
  const busy = save.isPending;
  return (
    <FoodDialog
      title={initial ? `${activityLabel(initial)} rule` : "Add progression rule"}
      busy={busy}
      onClose={onClose}
      onSubmit={() => {
        if (!text.trim()) return setProblem("Write the rule in your own words.");
        setProblem(null);
        save.mutate(text);
      }}
      submitLabel={busy ? "Saving…" : save.isError ? "Save again" : "Save"}
      danger={
        initial && (
          <button
            type="button"
            disabled={busy}
            onClick={() => save.mutate("")}
            className={dangerButton}
          >
            Remove
          </button>
        )
      }
    >
      {!initial && (
        <Field id="rule-activity" label="Activity">
          <select
            id="rule-activity"
            value={activity}
            onChange={(event) => setActivity(event.target.value as ActivityType)}
            className={inputClass}
          >
            {choices.map((a) => (
              <option key={a} value={a}>
                {activityLabel(a)}
              </option>
            ))}
          </select>
        </Field>
      )}
      <Field id="rule-text" label="Rule">
        <textarea
          id="rule-text"
          value={text}
          maxLength={MAX_RULE}
          rows={3}
          placeholder="Add 5 lb when every working set hits its reps"
          onChange={(event) => setText(event.target.value)}
          className={`${inputClass} min-h-24 py-2`}
        />
      </Field>
      <p className="text-xs text-muted">
        Koach follows it when it suggests your next targets, unless a system or an exercise in a
        workout has its own. Nothing changes until you apply a suggestion.
      </p>
      {(problem || save.error) && (
        <FailureNote>
          {problem ??
            (save.error instanceof ApiError && save.error.status === 422
              ? (save.error.details[0]?.problem ?? "Check the rule.")
              : "That didn't reach Koach. What you typed is still here.")}
        </FailureNote>
      )}
    </FoodDialog>
  );
}
