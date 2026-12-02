import { ConfirmSheet, type Preview } from "@/components/ConfirmSheet";
import { FailureNote, FoodDialog, secondaryButton } from "@/features/food/FoodDialog";
import { ExerciseListEditor } from "@/features/training/WorkoutsSheet";
import {
  type TemplateExerciseDraft,
  type WorkoutExerciseIn,
  exercisesIn,
  templateDrafts,
} from "@/features/training/templates";
import type { Exercise } from "@/features/training/training";
import { longDate } from "@/features/week/dates";
import type { PlanItem } from "@/features/week/plans";
import { ApiError, apiFetch } from "@/lib/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { programMark, workouts } from "./programs";

type Workout = NonNullable<PlanItem["workout"]>;

function readLaterWeeks(planItemId: string): Promise<Preview> {
  return apiFetch("/api/planned-workouts/{plan_item_id}/later-weeks", {
    params: { plan_item_id: planItemId },
  });
}

/**
 * Edit an unrecorded planned workout's exercises (PROP-2): save just this one,
 * or, for a workout a program planned from a template, "This and later
 * weeks…", whose confirmation lists every unrecorded workout of that run and
 * template from this week on and changes them together (PROP-9). Its targets
 * are the workout's own copy: the template and the program stay as they were.
 */
export function PlannedWorkoutSheet({
  item,
  workout,
  onClose,
}: {
  item: PlanItem;
  workout: Workout;
  onClose: () => void;
}) {
  const library = useQuery({ queryKey: ["exercises"], queryFn: () => apiFetch("/api/exercises") });
  if (library.data) {
    const exercises = [...library.data.exercises].sort((a, b) => a.name.localeCompare(b.name));
    return <Editor item={item} workout={workout} exercises={exercises} onClose={onClose} />;
  }
  // Nothing to save until the list reads: an empty list would replace the workout's.
  return (
    <FoodDialog
      title="Change the plan"
      busy={false}
      onClose={onClose}
      onSubmit={onClose}
      submitLabel="Close"
      closeOnly
    >
      {library.isError ? (
        <FailureNote>Koach couldn't load your exercises. Close and open this again.</FailureNote>
      ) : (
        <p className="text-sm text-muted">Loading the exercises…</p>
      )}
    </FoodDialog>
  );
}

function Editor({
  item,
  workout,
  exercises,
  onClose,
}: {
  item: PlanItem;
  workout: Workout;
  exercises: Exercise[];
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const byId = new Map(exercises.map((x) => [x.id, x]));
  const [drafts, setListDrafts] = useState<TemplateExerciseDraft[]>(() =>
    templateDrafts(workout, byId),
  );
  const [problem, setProblem] = useState<string | null>(null);
  // A problem shown is about the list as it was; any change clears it.
  const setDrafts = (f: (all: TemplateExerciseDraft[]) => TemplateExerciseDraft[]) => {
    setProblem(null);
    setListDrafts(f);
  };
  // What "This and later weeks" lists, with the exercises it sends.
  const [later, setLater] = useState<{ preview: Preview; body: WorkoutExerciseIn[] } | null>(null);
  const done = useRef(false);
  const mark = programMark(workout);
  const inRun = workout.program != null && workout.template_id != null;

  const refresh = () => queryClient.invalidateQueries({ queryKey: ["entries"] });
  const parsed = (): WorkoutExerciseIn[] | null => {
    const out = exercisesIn(drafts, byId);
    if (typeof out === "string") {
      setProblem(out);
      return null;
    }
    return out;
  };
  const save = useMutation({
    mutationFn: (body: WorkoutExerciseIn[]) =>
      apiFetch("/api/planned-workouts/{plan_item_id}", {
        method: "patch",
        params: { plan_item_id: item.id },
        body: { exercises: body },
      }),
    onSuccess: async () => {
      await refresh();
      onClose();
    },
  });
  const listLater = useMutation({
    mutationFn: async (body: WorkoutExerciseIn[]) => ({
      preview: await readLaterWeeks(item.id),
      body,
    }),
    onSuccess: setLater,
  });

  if (later) {
    return (
      <ConfirmSheet
        title="This and later weeks"
        note="Gives each of these the same exercises and sets. Recorded workouts stay as they were."
        counted={(n) => `${workouts(n)} to change`}
        preview={later.preview}
        reload={() => readLaterWeeks(item.id)}
        confirm={async (basis) => {
          await apiFetch("/api/planned-workouts/{plan_item_id}/later-weeks", {
            method: "put",
            params: { plan_item_id: item.id },
            body: { exercises: later.body, planned_workout_ids: basis },
          });
          await refresh();
          done.current = true;
        }}
        onClose={() => (done.current ? onClose() : setLater(null))}
        nothingLeft="Nothing left to change: each of these workouts has an outcome now, so its plan stays as it was."
      />
    );
  }

  const busy = save.isPending || listLater.isPending;
  const failed = save.error ?? listLater.error;
  return (
    <FoodDialog
      title="Change the plan"
      busy={busy}
      onClose={onClose}
      onSubmit={() => {
        const body = parsed();
        if (body) save.mutate(body);
      }}
      submitLabel={inRun ? "Save this one" : "Save"}
    >
      <p className="text-sm text-muted">
        {workout.name} · {mark ? `${mark} · ` : ""}Planned {longDate(item.local_date)}
      </p>
      {/* Matt's trap: typing what he lifted here changed the plan instead (T73). */}
      <p className="rounded-xl bg-sky-soft px-3 py-2 text-sm text-sky">
        This changes what's planned. To record what you did, use Did it as planned, or tell Koach
        what was different.
      </p>
      {inRun && (
        <p className="text-sm text-muted">
          Save just this workout, or change it for this and later weeks of the program.
        </p>
      )}
      <ExerciseListEditor drafts={drafts} exercises={exercises} setDrafts={setDrafts} />
      {inRun && (
        <button
          type="button"
          disabled={busy}
          onClick={() => {
            const body = parsed();
            if (body) listLater.mutate(body);
          }}
          className={`${secondaryButton} w-full`}
        >
          This and later weeks…
        </button>
      )}
      {(problem || failed) && (
        <FailureNote>
          {problem ??
            (failed instanceof ApiError && failed.code === "plan_item_recorded"
              ? "This workout has an outcome now, so its plan stays as it was."
              : failed instanceof ApiError && failed.status === 409
                ? failed.message
                : failed instanceof ApiError && failed.status === 422
                  ? (failed.details[0]?.problem ?? "Check the sets.")
                  : "That didn't reach Koach. What you typed is still here.")}
        </FailureNote>
      )}
    </FoodDialog>
  );
}
