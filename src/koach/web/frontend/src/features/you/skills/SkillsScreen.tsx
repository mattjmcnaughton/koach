import { sectionTitle } from "@/ui";
import { useState } from "react";
import { SkillSheet } from "./SkillSheet";
import { type SkillSummary, useSkills } from "./skills";
import { useToggleSkill } from "./useSkillWrites";

const ghost =
  "-mr-2 inline-flex min-h-11 items-center gap-1 rounded-2xl px-3 text-sm font-semibold text-pine-strong transition-colors [@media(hover:hover)]:hover:bg-pine-soft";

/** The skills list: each with its "when to use" line and an on or off switch. */
export function SkillsScreen() {
  const skills = useSkills();
  const [sheet, setSheet] = useState<{ skill?: SkillSummary } | null>(null);
  return (
    <>
      <section aria-labelledby="skills-title" className="rounded-3xl bg-card p-4 shadow-soft">
        <div className="flex items-center justify-between gap-2">
          <h2 id="skills-title" className={sectionTitle}>
            Your skills
          </h2>
          <button type="button" onClick={() => setSheet({})} className={ghost}>
            <svg viewBox="0 0 24 24" aria-hidden="true" className="size-4" fill="none">
              <path
                d="M12 5v14M5 12h14"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
              />
            </svg>
            New skill
          </button>
        </div>
        {skills.isError ? (
          <div
            role="alert"
            className="mt-2 rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger"
          >
            <p>Koach couldn't load your skills.</p>
            <button
              type="button"
              onClick={() => skills.refetch()}
              className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
            >
              Load again
            </button>
          </div>
        ) : !skills.data ? (
          <p className="mt-1 text-sm text-muted">Loading your skills…</p>
        ) : skills.data.length === 0 ? (
          <p className="mt-1 text-sm text-muted">
            None yet. A skill is a set of steps for one kind of request, such as “Deload week”.
          </p>
        ) : (
          <ul className="-mx-2 mt-1 divide-y divide-line">
            {skills.data.map((skill) => (
              <SkillRow key={skill.id} skill={skill} onEdit={() => setSheet({ skill })} />
            ))}
          </ul>
        )}
      </section>
      <p className="px-1 text-xs text-muted">
        The agent loads a skill when your request matches its “When to use”. A skill never changes
        what agents may do or the agent mode. External agents can read them; only you change them.
      </p>
      {sheet && <SkillSheet summary={sheet.skill} onClose={() => setSheet(null)} />}
    </>
  );
}

function SkillRow({ skill, onEdit }: { skill: SkillSummary; onEdit: () => void }) {
  const toggle = useToggleSkill(skill);
  // While it saves, the switch shows where it is going, which the refreshed list
  // then confirms; flipping the listed value would bounce once the list refreshes.
  const on = toggle.isPending ? toggle.variables : skill.enabled;
  return (
    <li className="py-1">
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={onEdit}
          className="flex min-h-11 min-w-0 flex-1 flex-col justify-center rounded-2xl p-2 text-left transition-colors [@media(hover:hover)]:hover:bg-cream"
        >
          <span className="flex items-center gap-2">
            <span className={`truncate text-sm font-semibold ${on ? "" : "text-muted"}`}>
              {skill.name}
            </span>
            {!on && (
              <span className="shrink-0 rounded-full bg-stone-soft px-2 py-0.5 text-xs font-semibold text-muted">
                Off
              </span>
            )}
          </span>
          <span className="block text-xs text-muted">{skill.when_to_use}</span>
        </button>
        <label className="relative inline-flex size-11 shrink-0 cursor-pointer items-center justify-center">
          <input
            type="checkbox"
            role="switch"
            aria-checked={on}
            aria-label={`Use ${skill.name}`}
            checked={on}
            disabled={toggle.isPending}
            onChange={() => toggle.mutate(!skill.enabled)}
            className="peer absolute inset-0 size-full cursor-pointer appearance-none rounded-full"
          />
          <span
            aria-hidden="true"
            className="pointer-events-none h-6 w-10 rounded-full bg-line-strong transition-colors peer-checked:bg-pine peer-focus-visible:ring-2 peer-focus-visible:ring-pine peer-focus-visible:ring-offset-2"
          />
          <span
            aria-hidden="true"
            className="pointer-events-none absolute left-1.5 size-5 rounded-full bg-card shadow-soft transition-transform peer-checked:translate-x-4"
          />
        </label>
      </div>
      {toggle.isError && (
        <p
          role="alert"
          className="mx-2 mb-1 rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger"
        >
          {toggle.failure}
        </p>
      )}
    </li>
  );
}
