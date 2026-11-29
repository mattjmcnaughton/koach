import { ApiError, apiFetch } from "@/lib/api";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { FailureNote, Field, FoodDialog, dangerButton, inputClass } from "./FoodDialog";
import { PortionsEditor } from "./PortionsEditor";
import { type Entry, type Meal, NUTRIENTS, type Nutrient, nutrientText } from "./food";
import {
  type PortionDraft,
  amount,
  emptyPortion,
  filled,
  newPortion,
  portionDraft,
  portionEdit,
  sameNumber,
} from "./portions";

type Props = {
  date: string;
  /** The meal to edit; absent to record a new one. */
  entry?: Entry & { meal: Meal };
  onClose: () => void;
};

// Record or edit a meal (FOOD-1, FOOD-2): a description, and portions or totals
// only. Only the date is needed (constitution 1.8). The IDs are chosen when the
// sheet opens, so saving again after a lost answer returns the same meal (3.4).
export function MealSheet({ date, entry, onClose }: Props) {
  const queryClient = useQueryClient();
  const meal = entry?.meal;
  const [id] = useState(() => entry?.id ?? crypto.randomUUID());
  const [usualId] = useState(() => crypto.randomUUID());
  const [description, setDescription] = useState(meal?.description ?? "");
  const [time, setTime] = useState(entry?.local_time?.slice(0, 5) ?? "");
  const [byPortions, setByPortions] = useState(meal ? meal.portions.length > 0 : true);
  const [portions, setPortions] = useState<PortionDraft[]>(() =>
    meal?.portions.length ? meal.portions.map(portionDraft) : [emptyPortion()],
  );
  const savedTotals = meal && meal.portions.length === 0 ? meal.totals : null;
  const [totals, setTotals] = useState<Record<Nutrient, string>>(
    () =>
      Object.fromEntries(NUTRIENTS.map(({ id: n }) => [n, savedTotals?.[n] ?? ""])) as Record<
        Nutrient,
        string
      >,
  );
  const [remember, setRemember] = useState(false);

  const done = async () => {
    await queryClient.invalidateQueries({ queryKey: ["entries"] });
    await queryClient.invalidateQueries({ queryKey: ["usual-meals"] });
    onClose();
  };

  const typedTotals = () =>
    Object.fromEntries(NUTRIENTS.map(({ id: n }) => [n, amount(totals[n])]));

  const save = useMutation({
    mutationFn: async () => {
      const localTime = time ? `${time}:00` : null;
      const kept = filled(portions);
      if (!entry) {
        const body = {
          id,
          local_date: date,
          local_time: localTime,
          description: description.trim() || null,
          ...(byPortions && kept.length
            ? { portions: kept.map(newPortion) }
            : { totals: byPortions ? {} : typedTotals() }),
        };
        // Saving again unchanged after a lost answer returns the stored meal; a 409
        // means it was stored before a later change, which the note says.
        await apiFetch("/api/meals", { method: "post", body });
      } else {
        // Only what the person changed, so an untouched estimate keeps its mark (1.5).
        const body: Record<string, unknown> = {};
        if (time !== (entry.local_time?.slice(0, 5) ?? "")) body.local_time = localTime;
        if (description.trim() !== (meal?.description ?? "")) {
          body.description = description.trim() || null;
        }
        if (byPortions) {
          body.portions = kept.map(portionEdit);
          if (savedTotals) {
            body.totals = Object.fromEntries(NUTRIENTS.map(({ id: n }) => [n, null]));
          }
        } else {
          if (meal?.portions.length) body.portions = [];
          const changed = Object.fromEntries(
            NUTRIENTS.filter(({ id: n }) => !sameNumber(totals[n], savedTotals?.[n] ?? null)).map(
              ({ id: n }) => [n, amount(totals[n])],
            ),
          );
          if (Object.keys(changed).length) body.totals = changed;
        }
        await apiFetch("/api/meals/{entry_id}", {
          method: "patch",
          params: { entry_id: id },
          body: body as never,
        });
      }
      if (remember) {
        await apiFetch("/api/usual-meals", {
          method: "post",
          body: {
            id: usualId,
            name: description.trim() || "Usual meal",
            words: description.trim() ? [description.trim()] : [],
            from_meal_id: id,
          },
        }).catch(async (error) => {
          // A 409 is a lost answer only if the usual meal is there; otherwise the
          // name is taken, which the note says.
          if (!(error instanceof ApiError && error.status === 409)) throw error;
          await apiFetch("/api/usual-meals/{usual_meal_id}", {
            params: { usual_meal_id: usualId },
          }).catch(() => {
            throw new ApiError(409, "usual_meal_name_taken", "Name taken.");
          });
        });
      }
    },
    onSuccess: done,
  });
  const remove = useMutation({
    mutationFn: () =>
      apiFetch("/api/entries/{entry_id}", { method: "delete", params: { entry_id: id } }),
    onSuccess: done,
  });
  const busy = save.isPending || remove.isPending;
  const failed = save.error ?? remove.error;
  const invalid = failed instanceof ApiError && failed.status === 422;
  const estimated = (n: Nutrient) =>
    !!savedTotals?.estimated.includes(n) && sameNumber(totals[n], savedTotals[n]);

  return (
    <FoodDialog
      title={entry ? "Edit meal" : "Add a meal"}
      busy={busy}
      onClose={onClose}
      onSubmit={() => save.mutate()}
      submitLabel={save.isPending ? "Saving…" : save.isError ? "Save again" : "Save"}
      danger={
        entry && (
          <button
            type="button"
            disabled={busy}
            onClick={() => remove.mutate()}
            className={dangerButton}
          >
            {remove.isPending ? "Deleting…" : "Delete"}
          </button>
        )
      }
    >
      {entry && entry.source !== "person" && (
        <p className="rounded-xl bg-plum-soft px-3 py-2 text-sm text-plum">
          ≈ marks values Koach estimated. Change one and it becomes your number.
        </p>
      )}
      <div className="grid grid-cols-[minmax(0,1fr)_8rem] gap-3">
        <Field id="meal-description" label="What you ate">
          <input
            id="meal-description"
            value={description}
            placeholder="Oats with berries"
            autoComplete="off"
            onChange={(event) => setDescription(event.target.value)}
            className={inputClass}
          />
        </Field>
        <Field id="meal-time" label="Time">
          <input
            id="meal-time"
            type="time"
            value={time}
            onChange={(event) => setTime(event.target.value)}
            className={inputClass}
          />
        </Field>
      </div>

      <fieldset>
        <legend className="sr-only">Record</legend>
        <div className="grid grid-cols-2 gap-2">
          {[
            { value: true, label: "Portions" },
            { value: false, label: "Totals only" },
          ].map((choice) => (
            <label
              key={choice.label}
              className={`relative flex min-h-11 items-center justify-center rounded-xl border px-2 text-sm font-semibold transition-colors ${
                byPortions === choice.value
                  ? "border-pine bg-pine-soft text-pine-strong"
                  : "border-edge bg-card text-ink [@media(hover:hover)]:hover:bg-cream"
              }`}
            >
              <input
                type="radio"
                name="meal-record"
                checked={byPortions === choice.value}
                onChange={() => setByPortions(choice.value)}
                className="absolute inset-0 size-full cursor-pointer appearance-none rounded-xl"
              />
              {choice.label}
            </label>
          ))}
        </div>
      </fieldset>

      {byPortions ? (
        <>
          <PortionsEditor portions={portions} onChange={setPortions} />
          {meal && meal.portions.length > 0 && (
            <p className="rounded-xl bg-pine-soft px-3 py-2 text-sm text-pine-strong">
              Saved as{" "}
              {NUTRIENTS.map(({ id: n }) => nutrientText(meal.totals, n))
                .filter(Boolean)
                .join(" · ") || "nothing known yet"}
            </p>
          )}
        </>
      ) : (
        <div className="grid grid-cols-4 gap-2">
          {NUTRIENTS.map(({ id: n, label, unit, short }) => (
            <Field
              key={n}
              id={`meal-${n}`}
              label={unit === "kcal" ? "kcal" : `${short ?? label} (${unit})`}
              estimate={estimated(n)}
            >
              <input
                id={`meal-${n}`}
                inputMode="decimal"
                autoComplete="off"
                placeholder="—"
                value={totals[n]}
                onChange={(event) => setTotals({ ...totals, [n]: event.target.value })}
                className={`${inputClass} px-2 tabular-nums`}
              />
            </Field>
          ))}
        </div>
      )}

      <label className="flex min-h-11 items-center gap-3 text-sm">
        <input
          type="checkbox"
          checked={remember}
          onChange={(event) => setRemember(event.target.checked)}
          className="size-5 accent-pine"
        />
        Remember as a usual meal
      </label>

      {failed && (
        <FailureNote>
          {invalid
            ? "Check the numbers: each is 0 or more, and every portion needs its food."
            : failed instanceof ApiError && failed.code === "usual_meal_name_taken"
              ? "The meal is saved. You already have a usual meal with this name, so change what you ate to remember it."
              : failed instanceof ApiError && failed.status === 409
                ? "Koach saved this meal before your last change. Open it from Today's log to change it."
                : "That didn't reach Koach. What you typed is still here."}
        </FailureNote>
      )}
    </FoodDialog>
  );
}
