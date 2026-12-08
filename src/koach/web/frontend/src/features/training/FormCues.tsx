import { ApiError, apiFetch } from "@/lib/api";
import { FailureNote, Icon, ghostButton, inkTextButton, inputClass, primaryButton } from "@/ui";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import type { Exercise } from "./training";

/** The most cues a list keeps, and the longest cue, as the server refuses more. */
const MOST = 6;
const LONGEST = 80;

/**
 * An exercise's form cues: Koach's for a seeded exercise until the person
 * writes their own, which replace Koach's whole. Edit gives one field per cue;
 * "Use Koach's cues" drops their list. Shown on the live workout and in the
 * exercise library.
 */
export function FormCues({ exercise }: { exercise: Exercise }) {
  const [editing, setEditing] = useState(false);
  if (editing) return <CueEditor exercise={exercise} onDone={() => setEditing(false)} />;
  const cues = exercise.form_cues;
  return (
    <div className="space-y-1.5">
      {cues.length > 0 ? (
        <ol aria-label={`${exercise.name} form cues`} className="space-y-1 text-sm text-ink">
          {cues.map((cue, i) => (
            // Cues may repeat, and the list is replaced whole, so the index is a stable key.
            // biome-ignore lint/suspicious/noArrayIndexKey: see above
            <li key={i} className="flex gap-2">
              <span className="w-4 shrink-0 text-right text-xs leading-5 font-semibold text-faint tabular-nums">
                {i + 1}
              </span>
              <span className="min-w-0 break-words">{cue}</span>
            </li>
          ))}
        </ol>
      ) : (
        <p className="text-sm text-muted">
          {exercise.form_cues_own ? "You've hidden the cues." : "No cues yet."}
        </p>
      )}
      <div className="flex items-center justify-between gap-2 pl-6">
        <span className="text-xs text-muted">
          {exercise.form_cues_own ? "Your cues" : cues.length > 0 ? "Koach's cues" : ""}
        </span>
        <button
          type="button"
          onClick={() => setEditing(true)}
          aria-label={`Edit cues for ${exercise.name}`}
          className="tap-44 text-xs font-semibold text-pine-strong"
        >
          {cues.length > 0 ? "Edit cues" : "Add cues"}
        </button>
      </div>
    </div>
  );
}

function CueEditor({ exercise, onDone }: { exercise: Exercise; onDone: () => void }) {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState(() =>
    exercise.form_cues.length > 0 ? exercise.form_cues : [""],
  );
  const save = useMutation({
    mutationFn: (cues: string[] | null) =>
      apiFetch("/api/exercises/{exercise_id}/form-cues", {
        method: "put",
        params: { exercise_id: exercise.id },
        body: { cues },
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["exercises"] });
      onDone();
    },
  });
  const kept = draft.map((c) => c.trim()).filter(Boolean);
  return (
    <div className="space-y-2">
      <ul className="space-y-1.5">
        {draft.map((cue, i) => (
          // Fields are edited in place and removed by position.
          // biome-ignore lint/suspicious/noArrayIndexKey: see above
          <li key={i} className="flex items-center gap-1.5">
            <input
              aria-label={`Cue ${i + 1}`}
              value={cue}
              maxLength={LONGEST}
              autoComplete="off"
              placeholder="Brace before you descend"
              onChange={(e) => setDraft(draft.map((c, j) => (j === i ? e.target.value : c)))}
              className={`${inputClass} min-h-10 py-1.5 text-sm`}
            />
            <button
              type="button"
              aria-label={`Remove cue ${i + 1}`}
              onClick={() => setDraft(draft.filter((_, j) => j !== i))}
              className="grid size-10 shrink-0 place-items-center rounded-xl text-muted [@media(hover:hover)]:hover:bg-line"
            >
              <Icon name="close" />
            </button>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap items-center justify-between gap-1">
        <button
          type="button"
          disabled={draft.length >= MOST}
          onClick={() => setDraft([...draft, ""])}
          className={`${ghostButton} -ml-2.5 disabled:opacity-50`}
        >
          <Icon name="plus" /> Add a cue
        </button>
        {exercise.form_cues_own && exercise.seeded && (
          <button
            type="button"
            disabled={save.isPending}
            onClick={() => save.mutate(null)}
            className={inkTextButton}
          >
            Use Koach's cues
          </button>
        )}
      </div>
      {save.isError && (
        <FailureNote>
          {save.error instanceof ApiError && save.error.status === 422
            ? `Keep it to ${MOST} cues of at most ${LONGEST} characters.`
            : "That didn't reach Koach. What you typed is still here."}
        </FailureNote>
      )}
      <div className="flex justify-end gap-2">
        <button
          type="button"
          onClick={onDone}
          className="inline-flex min-h-11 items-center rounded-2xl bg-cream-deep px-4 text-sm font-semibold"
        >
          Cancel
        </button>
        <button
          type="button"
          disabled={save.isPending}
          onClick={() => save.mutate(kept)}
          className={`${primaryButton} disabled:opacity-50`}
        >
          {save.isPending ? "Saving…" : "Save cues"}
        </button>
      </div>
    </div>
  );
}
