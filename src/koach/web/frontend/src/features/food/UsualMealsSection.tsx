import { ApiError, apiFetch } from "@/lib/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { FailureNote, Field, FoodDialog, dangerButton, inputClass } from "./FoodDialog";
import { PortionsEditor } from "./PortionsEditor";
import { type UsualMeal, nutrientText } from "./food";
import { type PortionDraft, filled, portionDraft, portionEdit } from "./portions";

// Usual meals in You (FOOD-3): each with its portions and the words that identify
// it, to edit or remove. Editing one never changes meals already recorded from it.
export function UsualMealsSection() {
  const usual = useQuery({
    queryKey: ["usual-meals"],
    queryFn: () => apiFetch("/api/usual-meals"),
  });
  const [editing, setEditing] = useState<UsualMeal | null>(null);
  return (
    <section aria-labelledby="usual-title" className="rounded-3xl bg-card p-4 shadow-soft">
      <h2 id="usual-title" className="font-display text-lg font-semibold">
        Usual meals
      </h2>
      {usual.isError ? (
        <div role="alert" className="mt-2 rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
          <p>Koach couldn't load your usual meals.</p>
          <button
            type="button"
            onClick={() => usual.refetch()}
            className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
          >
            Load again
          </button>
        </div>
      ) : !usual.data ? (
        <p className="mt-1 text-sm text-muted">Loading usual meals…</p>
      ) : usual.data.usual_meals.length === 0 ? (
        <p className="mt-1 text-sm text-muted">
          None yet. Tick “Remember as a usual meal” when you add one.
        </p>
      ) : (
        <ul className="-mx-2 mt-1">
          {usual.data.usual_meals.map((meal) => (
            <li key={meal.id}>
              <button
                type="button"
                onClick={() => setEditing(meal)}
                className="flex min-h-11 w-full items-center gap-3 rounded-2xl p-2 text-left transition-colors [@media(hover:hover)]:hover:bg-cream"
              >
                <span className="min-w-0 flex-1">
                  <span className="block text-sm font-semibold">{meal.name}</span>
                  <span className="block truncate text-xs text-muted">
                    {meal.portions.map((p) => p.food).join(", ") || "No portions"}
                  </span>
                </span>
                <span className="shrink-0 text-xs text-muted tabular-nums">
                  {nutrientText(meal.totals, "calories") ?? "—"}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {editing && (
        <UsualMealSheet key={editing.id} meal={editing} onClose={() => setEditing(null)} />
      )}
    </section>
  );
}

function UsualMealSheet({ meal, onClose }: { meal: UsualMeal; onClose: () => void }) {
  const queryClient = useQueryClient();
  const [name, setName] = useState(meal.name);
  const [words, setWords] = useState(meal.words.join(", "));
  const [portions, setPortions] = useState<PortionDraft[]>(() => meal.portions.map(portionDraft));
  const done = async () => {
    await queryClient.invalidateQueries({ queryKey: ["usual-meals"] });
    onClose();
  };
  const save = useMutation({
    mutationFn: () =>
      apiFetch("/api/usual-meals/{usual_meal_id}", {
        method: "patch",
        params: { usual_meal_id: meal.id },
        body: {
          name: name.trim(),
          words: words
            .split(",")
            .map((w) => w.trim())
            .filter(Boolean),
          portions: filled(portions).map(portionEdit) as never,
        },
      }),
    onSuccess: done,
  });
  const remove = useMutation({
    mutationFn: () =>
      apiFetch("/api/usual-meals/{usual_meal_id}", {
        method: "delete",
        params: { usual_meal_id: meal.id },
      }),
    onSuccess: done,
  });
  const busy = save.isPending || remove.isPending;
  const failed = save.error ?? remove.error;
  return (
    <FoodDialog
      title="Edit usual meal"
      busy={busy}
      onClose={onClose}
      onSubmit={() => save.mutate()}
      submitLabel={save.isPending ? "Saving…" : save.isError ? "Save again" : "Save"}
      danger={
        <button
          type="button"
          disabled={busy}
          onClick={() => remove.mutate()}
          className={dangerButton}
        >
          {remove.isPending ? "Removing…" : "Remove"}
        </button>
      }
    >
      <Field id="usual-name" label="Name">
        <input
          id="usual-name"
          value={name}
          autoComplete="off"
          onChange={(event) => setName(event.target.value)}
          className={inputClass}
        />
      </Field>
      <Field id="usual-words" label="Words that identify it">
        <input
          id="usual-words"
          value={words}
          autoComplete="off"
          placeholder="oats, usual breakfast"
          onChange={(event) => setWords(event.target.value)}
          className={inputClass}
        />
      </Field>
      <PortionsEditor portions={portions} onChange={setPortions} />
      <p className="text-xs text-muted">Meals you've already recorded keep their portions.</p>
      {failed && (
        <FailureNote>
          {failed instanceof ApiError && failed.status === 409
            ? "You have another usual meal with this name."
            : failed instanceof ApiError && failed.status === 422
              ? "Give it a name, a food for each portion, and numbers of 0 or more."
              : "That didn't reach Koach. What you typed is still here."}
        </FailureNote>
      )}
    </FoodDialog>
  );
}
