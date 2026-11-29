import { ApiError, apiFetch } from "@/lib/api";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type SkillSummary, skillsKey } from "./skills";

/** The sentence for a skill write that failed; the person's input stays put. */
export function skillFailure(error: unknown, name: string): string {
  if (error instanceof ApiError) {
    if (error.code === "skill_exists")
      return `You already have a skill named “${name.trim()}”, whatever its capitals. Choose another name.`;
    if (error.code === "stale_revision")
      return "This skill was changed in another tab or on another device. What you typed is still here; Save again replaces that version.";
    if (error.code === "not_found") return "This skill was deleted somewhere else.";
    if (error.status === 422) return "Check the fields: one is empty or too long.";
  }
  return "That didn't reach Koach. What you typed is still here.";
}

/** Turn a skill on or off from the list, edited from the revision listed. */
export function useToggleSkill(skill: SkillSummary) {
  const client = useQueryClient();
  const toggle = useMutation({
    mutationFn: (enabled: boolean) =>
      apiFetch("/api/agent/skills/{skill_id}", {
        method: "patch",
        params: { skill_id: skill.id },
        body: { expected_revision: skill.revision, enabled },
      }),
    // A stale list is refreshed either way, so the next tap starts from what is saved.
    onSettled: () => client.invalidateQueries({ queryKey: skillsKey }),
  });
  const failure =
    toggle.error instanceof ApiError && toggle.error.code === "stale_revision"
      ? `${skill.name} was changed somewhere else, so it stayed ${skill.enabled ? "on" : "off"}. Try again.`
      : `That didn't reach Koach, so ${skill.name} is still ${skill.enabled ? "on" : "off"}. Try again.`;
  return { ...toggle, failure };
}
