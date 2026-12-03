import { todayIn } from "@/features/log/measurements";
import { timeIn } from "@/features/today/today";
import { spoken } from "@/features/you/reminders";
import { ApiError, apiFetch } from "@/lib/api";
import {
  FailureNote,
  Field,
  Icon,
  Sheet,
  dangerButton,
  ghostButton,
  inputClass,
  toast,
} from "@/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { PortionsEditor } from "./PortionsEditor";
import {
  type Entry,
  type Meal,
  NUTRIENTS,
  type Nutrient,
  type UsualMeal,
  nutrientText,
  usualMealsQuery,
} from "./food";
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

// Record or edit a meal (FOOD-1, FOOD-2, mock 2): a new meal opens on the usual
// meals, each recorded in one tap, then what was eaten, the time as "Now", and
// Save; portions or totals only sit behind "Add portions and nutrition". Only
// the date is needed (constitution 1.8). The IDs are chosen when the sheet
// opens, so saving again after a lost answer returns the same meal (3.4).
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
  // An edit opens on what it holds; a new meal on its description alone.
  const [details, setDetails] = useState(
    !!meal && (meal.portions.length > 0 || NUTRIENTS.some(({ id: n }) => savedTotals?.[n])),
  );
  const [timing, setTiming] = useState(!!entry);
  const timeInput = useRef<HTMLInputElement>(null);
  // Changing the time from Now moves focus to the field it opens.
  const moved = useRef(false);
  useEffect(() => {
    if (timing && moved.current) timeInput.current?.focus();
  }, [timing]);
  // An untouched Now is fixed at the first Save, so Save again sends the same meal (3.4).
  const savedNow = useRef<string | null>(null);
  const usual = useQuery({ ...usualMealsQuery, enabled: !entry });
  // "Now" is the profile's clock (constitution 6.1), and only on today.
  const profile = useQuery({
    queryKey: ["profile"],
    queryFn: () => apiFetch("/api/profile"),
    enabled: !entry,
    staleTime: Number.POSITIVE_INFINITY,
  });
  const zone = profile.data?.time_zone;
  const now = zone && date === todayIn(zone) ? timeIn(zone) : null;

  const done = async (message: string) => {
    await queryClient.invalidateQueries({ queryKey: ["entries"] });
    await queryClient.invalidateQueries({ queryKey: ["usual-meals"] });
    onClose();
    toast(message);
  };

  const typedTotals = () =>
    Object.fromEntries(NUTRIENTS.map(({ id: n }) => [n, amount(totals[n])]));

  const save = useMutation({
    mutationFn: async () => {
      if (!timing) savedNow.current ??= now;
      const typed = timing ? time : (savedNow.current ?? "");
      const localTime = typed ? `${typed}:00` : null;
      const kept = filled(portions);
      if (!entry) {
        const body = {
          id,
          local_date: date,
          local_time: localTime,
          description: description.trim() || null,
          ...(!details
            ? { totals: {} }
            : byPortions && kept.length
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
        if (!details) {
          // Nothing behind the disclosure was opened, so nothing there changed.
        } else if (byPortions) {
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
    onSuccess: () => done(`${description.trim() || "Meal"} saved`),
  });
  const remove = useMutation({
    mutationFn: () =>
      apiFetch("/api/entries/{entry_id}", { method: "delete", params: { entry_id: id } }),
    onSuccess: () => done("Meal deleted"),
  });
  const busy = save.isPending || remove.isPending;
  const failed = save.error ?? remove.error;
  const invalid = failed instanceof ApiError && failed.status === 422;
  const estimated = (n: Nutrient) =>
    !!savedTotals?.estimated.includes(n) && sameNumber(totals[n], savedTotals[n]);

  return (
    <Sheet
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
      {!entry && usual.isError && (
        <FailureNote>
          Koach couldn't load your usual meals.{" "}
          <button type="button" onClick={() => usual.refetch()} className="font-semibold underline">
            Load again
          </button>
        </FailureNote>
      )}
      {!entry && !!usual.data?.usual_meals.length && (
        <div>
          <p className="mb-2 text-sm font-semibold">Your usual meals</p>
          <ul aria-label="Usual meals to record" className="flex flex-wrap gap-2">
            {usual.data.usual_meals.map((m) => (
              <li key={m.id}>
                <UsualMealChip
                  date={date}
                  now={now}
                  meal={m}
                  onRecorded={() => done(`${m.name} saved`)}
                />
              </li>
            ))}
          </ul>
        </div>
      )}
      <Field id="meal-description" label="What did you eat?">
        <input
          id="meal-description"
          value={description}
          placeholder="Oats with berries"
          autoComplete="off"
          onChange={(event) => setDescription(event.target.value)}
          className={inputClass}
        />
      </Field>
      {timing ? (
        <Field id="meal-time" label="Time">
          <input
            id="meal-time"
            ref={timeInput}
            type="time"
            value={time}
            onChange={(event) => setTime(event.target.value)}
            className={inputClass}
          />
        </Field>
      ) : (
        <div className="flex items-center justify-between gap-3">
          <span className="text-sm text-muted">Time</span>
          <button
            type="button"
            onClick={() => {
              setTime(now ?? "");
              moved.current = true;
              setTiming(true);
            }}
            className="inline-flex min-h-9 items-center rounded-full bg-cream-deep px-3 text-xs font-semibold tabular-nums [@media(hover:hover)]:hover:bg-line"
          >
            {now ? `Now · ${spoken(now)}` : "Add a time"}
          </button>
        </div>
      )}

      {details ? (
        <div className="space-y-3">
          <div className="flex items-baseline justify-between gap-3">
            <h3 className="text-sm font-semibold">{byPortions ? "Portions" : "Totals"}</h3>
            <button
              type="button"
              onClick={() => setByPortions(!byPortions)}
              className={`${ghostButton} -mr-2.5`}
            >
              {byPortions ? "Totals only" : "Portions instead"}
            </button>
          </div>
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
        </div>
      ) : (
        <button type="button" onClick={() => setDetails(true)} className={`${ghostButton} -ml-2.5`}>
          <Icon name="plus" />
          Add portions and nutrition
        </button>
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
    </Sheet>
  );
}

// A usual meal in one tap, with its own portions and marks (FOOD-4, D5). The
// tap's entry ID and time are kept until it succeeds, so a retried tap records
// the meal once (3.4).
function UsualMealChip({
  date,
  now,
  meal,
  onRecorded,
}: {
  date: string;
  /** The profile's clock on today; null on another day, which gets no time. */
  now: string | null;
  meal: UsualMeal;
  onRecorded: () => Promise<void>;
}) {
  const attempt = useRef<{ id: string; time: string | null } | null>(null);
  const record = useMutation({
    mutationFn: () => {
      attempt.current ??= { id: crypto.randomUUID(), time: now ? `${now}:00` : null };
      const { id, time } = attempt.current;
      return apiFetch("/api/meals", {
        method: "post",
        body: {
          id,
          local_date: date,
          local_time: time,
          description: meal.name,
          usual_meal_id: meal.id,
        },
      });
    },
    onSuccess: onRecorded,
  });
  const calories = nutrientText(meal.totals, "calories");
  return (
    <div className="space-y-1">
      <button
        type="button"
        disabled={record.isPending}
        onClick={() => record.mutate()}
        aria-label={`Record ${meal.name}${calories ? `, ${calories}` : ""}`}
        className="inline-flex min-h-9 items-center gap-1.5 rounded-full bg-pine-soft px-3 text-xs font-semibold text-pine-strong transition-[background-color,transform] active:scale-[0.98] disabled:opacity-60 [@media(hover:hover)]:hover:bg-cream-deep"
      >
        {meal.name}
        {calories && <span className="font-normal text-muted tabular-nums">{calories}</span>}
      </button>
      {record.isError && <FailureNote>That didn't reach Koach. Tap it again.</FailureNote>}
    </div>
  );
}
