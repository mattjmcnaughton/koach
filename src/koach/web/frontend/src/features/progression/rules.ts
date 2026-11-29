import { apiFetch } from "@/lib/api";
import type { components } from "@/lib/api.gen";
import { useQuery } from "@tanstack/react-query";

// Progression rules on screen (T56, TRN-9, SEA-9, D30): the person's words on
// an activity type (You), a system (Season) or a template's exercise (the
// workout editor). Koach's agent follows the most specific one; there is no
// rules engine here, only the words.

export type Rule = components["schemas"]["ProgressionRuleOut"];
export type Scope = components["schemas"]["ScopeIn"];

export const MAX_RULE = 1000;
export const rulesKey = ["progression-rules"] as const;

export function useRules() {
  return useQuery({ queryKey: rulesKey, queryFn: () => apiFetch("/api/progression-rules") });
}

/** The rule set on exactly this scope, if any; a system's or exercise's never falls back. */
export function ruleFor(rules: Rule[] | undefined, scope: Scope): Rule | undefined {
  return rules?.find((r) =>
    scope.workout_exercise_id
      ? r.scope.workout_exercise_id === scope.workout_exercise_id
      : scope.system_id
        ? r.scope.system_id === scope.system_id
        : r.scope.kind === "activity_type" && r.scope.activity_type === scope.activity_type,
  );
}

/**
 * Makes a scope's rule read `text`: sets it when the words changed, removes it
 * when they are blank, and does nothing when they are the same. `id` is used
 * only when the scope has no rule yet, so a retried save sets one rule.
 */
export async function writeRule(
  existing: Rule | undefined,
  scope: Scope,
  text: string,
  id: string,
): Promise<void> {
  const words = text.trim();
  if (!words) {
    if (existing)
      await apiFetch("/api/progression-rules/{rule_id}", {
        method: "delete",
        params: { rule_id: existing.id },
      });
    return;
  }
  if (existing?.text === words) return;
  await apiFetch("/api/progression-rules", {
    method: "put",
    body: { id: existing?.id ?? id, scope, text: words },
  });
}
