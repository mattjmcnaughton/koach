import { SafeText } from "@/components/SafeText";
import { useConversationOpener } from "@/components/TellKoach";
import { STARTS, improveSkill } from "@/features/conversation/conversation";
import {
  FailureNote,
  Field,
  FoodDialog as Sheet,
  dangerButton,
  inputClass,
} from "@/features/food/FoodDialog";
import { ApiError, apiFetch } from "@/lib/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { lengthNote, tooLong } from "../instructions/instructions";
import {
  SKILL_INSTRUCTIONS_MAX,
  SKILL_NAME_MAX,
  SKILL_WHEN_TO_USE_MAX,
  type Skill,
  type SkillDraft,
  type SkillSummary,
  draftProblem,
  skillsKey,
} from "./skills";
import { skillFailure } from "./useSkillWrites";

const blank: SkillDraft = { name: "", when_to_use: "", instructions: "" };

/** A new skill, or one to edit once its instructions have loaded. */
export function SkillSheet({ summary, onClose }: { summary?: SkillSummary; onClose: () => void }) {
  const skill = useQuery({
    queryKey: [...skillsKey, summary?.id],
    queryFn: () =>
      apiFetch("/api/agent/skills/{skill_id}", { params: { skill_id: summary?.id ?? "" } }),
    enabled: summary !== undefined,
    retry: false,
    // Dropped once the sheet closes, so reopening never fills the form from an old
    // copy, such as one from before the list's switch turned the skill off.
    gcTime: 0,
  });
  if (!summary) return <Form onClose={onClose} />;
  if (skill.data) return <Form skill={skill.data} onClose={onClose} />;
  return (
    <Sheet
      title={summary.name}
      busy={false}
      onClose={onClose}
      onSubmit={() => skill.refetch()}
      submitLabel="Load again"
    >
      {skill.isError ? (
        <FailureNote>Koach couldn't load this skill.</FailureNote>
      ) : (
        <p className="text-sm text-muted">Loading…</p>
      )}
    </Sheet>
  );
}

function Form({ skill, onClose }: { skill?: Skill; onClose: () => void }) {
  const client = useQueryClient();
  // Chosen when the sheet opens, so Save again after a lost answer repeats the create.
  const [id] = useState(() => skill?.id ?? crypto.randomUUID());
  const [draft, setDraft] = useState<SkillDraft>(
    skill
      ? { name: skill.name, when_to_use: skill.when_to_use, instructions: skill.instructions }
      : blank,
  );
  const [enabled, setEnabled] = useState(skill?.enabled ?? true);
  const [base, setBase] = useState(skill?.revision ?? 0);
  const [shown, setShown] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const problem = draftProblem(draft);
  const set = (change: Partial<SkillDraft>) => {
    setShown(false);
    setDraft({ ...draft, ...change });
  };

  const done = async () => {
    await client.invalidateQueries({ queryKey: skillsKey });
    onClose();
  };
  const edit = (revision: number) =>
    apiFetch("/api/agent/skills/{skill_id}", {
      method: "patch",
      params: { skill_id: id },
      body: { expected_revision: revision, ...draft, enabled },
    });
  const save = useMutation({
    mutationFn: async () => {
      if (skill) return edit(base);
      try {
        return await apiFetch("/api/agent/skills", {
          method: "post",
          body: { id, ...draft, enabled },
        });
      } catch (error) {
        // An earlier Save went through but its answer was lost, and the person
        // has changed something since: save the change onto that skill.
        if (!(error instanceof ApiError && error.code === "conflict")) throw error;
        return edit(base);
      }
    },
    onSuccess: done,
    onError: async (error) => {
      if (!(error instanceof ApiError && error.code === "stale_revision")) return;
      // Edit from the newer revision, so Save again replaces it knowingly. If that
      // read fails too, Save again reads it again.
      try {
        const latest = await apiFetch("/api/agent/skills/{skill_id}", { params: { skill_id: id } });
        setBase(latest.revision);
      } catch {}
    },
  });
  const remove = useMutation({
    mutationFn: () =>
      apiFetch("/api/agent/skills/{skill_id}", { method: "delete", params: { skill_id: id } }),
    onSuccess: done,
  });
  const busy = save.isPending || remove.isPending;
  const failed = save.error ?? remove.error;
  const { start } = useConversationOpener();
  // Q12 default: drafting starts here, and the draft comes back as an offer.
  const draftWithKoach = () => {
    onClose();
    start({
      starter: "draft_skill",
      text: skill ? improveSkill(skill.name) : STARTS.draft_skill.text,
    });
  };

  return (
    <Sheet
      title={skill ? skill.name : "New skill"}
      busy={busy}
      onClose={onClose}
      onSubmit={() => (problem ? setShown(true) : save.mutate())}
      submitLabel={save.isPending ? "Saving…" : save.isError ? "Save again" : "Save"}
      danger={
        skill && (
          <button
            type="button"
            disabled={busy}
            onClick={() => (confirming ? remove.mutate() : setConfirming(true))}
            className={dangerButton}
          >
            {remove.isPending ? "Deleting…" : confirming ? "Yes, delete" : "Delete"}
          </button>
        )
      }
    >
      <div className="flex items-center gap-3 rounded-2xl bg-plum-soft/60 p-3">
        <p className="min-w-0 flex-1 text-xs text-muted">
          Koach asks a few questions, then offers the whole skill. Nothing is saved until you apply
          it.
        </p>
        <button
          type="button"
          disabled={busy}
          onClick={draftWithKoach}
          className="inline-flex min-h-11 shrink-0 items-center rounded-2xl border border-plum/30 bg-card px-4 text-sm font-semibold text-plum disabled:opacity-50 [@media(hover:hover)]:hover:border-plum"
        >
          Draft with Koach
        </button>
      </div>
      <Field id="skill-name" label="Name">
        <input
          id="skill-name"
          autoComplete="off"
          placeholder="Deload week"
          value={draft.name}
          onChange={(event) => set({ name: event.target.value })}
          className={inputClass}
        />
        <Count text={draft.name.trim()} max={SKILL_NAME_MAX} />
      </Field>
      <Field id="skill-when" label="When to use">
        <input
          id="skill-when"
          autoComplete="off"
          placeholder="When I say it's a deload week"
          value={draft.when_to_use}
          onChange={(event) => set({ when_to_use: event.target.value })}
          className={inputClass}
        />
        <Count text={draft.when_to_use.trim()} max={SKILL_WHEN_TO_USE_MAX} />
      </Field>
      <Field id="skill-instructions" label="Instructions">
        <textarea
          id="skill-instructions"
          rows={6}
          placeholder="Plan each lift at about 60% of its usual load, with the same sets."
          value={draft.instructions}
          onChange={(event) => set({ instructions: event.target.value })}
          className={`${inputClass} resize-y py-2`}
        />
        <Count text={draft.instructions} max={SKILL_INSTRUCTIONS_MAX} />
      </Field>
      {draft.instructions.trim() && (
        <details className="rounded-2xl bg-cream p-3 text-sm">
          <summary className="cursor-pointer font-semibold">Preview</summary>
          <SafeText text={draft.instructions} className="mt-2" />
        </details>
      )}
      <label className="flex min-h-11 cursor-pointer items-center gap-3">
        <input
          type="checkbox"
          checked={enabled}
          onChange={(event) => setEnabled(event.target.checked)}
          className="size-5 accent-pine"
        />
        <span className="text-sm font-semibold">On: the agent may use it</span>
      </label>
      {shown && problem ? (
        <FailureNote>{problem}</FailureNote>
      ) : (
        failed && <FailureNote>{skillFailure(failed, draft.name)}</FailureNote>
      )}
    </Sheet>
  );
}

function Count({ text, max }: { text: string; max: number }) {
  const note = lengthNote(text, max);
  if (!note) return null;
  return (
    <p className={`text-xs tabular-nums ${tooLong(text, max) ? "text-danger" : "text-muted"}`}>
      {note}
    </p>
  );
}
