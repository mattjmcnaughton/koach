// Skills (AGT-24, TDD 8b): named instructions an agent loads when a request
// matches. Only the person writes them, from this browser session.
import { type ApiResult, apiFetch } from "@/lib/api";
import { useQuery } from "@tanstack/react-query";
import { tooLong } from "../instructions/instructions";

export type SkillSummary = ApiResult<"/api/agent/skills">["skills"][number];
export type Skill = ApiResult<"/api/agent/skills/{skill_id}">;

/** The server's limits, in models/agent_instructions.py. */
export const SKILL_NAME_MAX = 60;
export const SKILL_WHEN_TO_USE_MAX = 300;
export const SKILL_INSTRUCTIONS_MAX = 20_000;

export const skillsKey = ["agent-skills"] as const;

export function useSkills() {
  return useQuery({
    queryKey: skillsKey,
    queryFn: () => apiFetch("/api/agent/skills"),
    retry: false,
    select: (data) => data.skills,
  });
}

export type SkillDraft = { name: string; when_to_use: string; instructions: string };

/** What stops a draft from saving, as the line above the sheet's actions, or null. */
export function draftProblem(draft: SkillDraft): string | null {
  if (!draft.name.trim()) return "Give the skill a name.";
  if (tooLong(draft.name.trim(), SKILL_NAME_MAX))
    return `Keep the name to ${SKILL_NAME_MAX} characters.`;
  if (!draft.when_to_use.trim()) return "Say when the agent should use it.";
  if (tooLong(draft.when_to_use.trim(), SKILL_WHEN_TO_USE_MAX))
    return `Keep “When to use” to ${SKILL_WHEN_TO_USE_MAX} characters.`;
  if (tooLong(draft.instructions, SKILL_INSTRUCTIONS_MAX))
    return `Keep the instructions to ${SKILL_INSTRUCTIONS_MAX.toLocaleString("en-US")} characters.`;
  return null;
}

/** You's summary: "None yet", "2 skills", or "3 skills, 1 off". */
export function skillsSummary(skills: SkillSummary[]): string {
  if (skills.length === 0) return "None yet";
  const off = skills.filter((skill) => !skill.enabled).length;
  const count = `${skills.length} ${skills.length === 1 ? "skill" : "skills"}`;
  return off === 0 ? count : `${count}, ${off} off`;
}
