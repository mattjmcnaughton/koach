import { type UsualMeal, usualMealsQuery } from "@/features/food/food";
import { MeasurementSheet } from "@/features/log/MeasurementSheet";
import {
  type Units,
  bodyWeightsQuery,
  displayNumber,
  formatValue,
  unitFor,
} from "@/features/log/measurements";
import { useOffDays } from "@/features/off-days/offDays";
import { ReflectionSheet } from "@/features/reflections/ReflectionSheet";
import { apiFetch } from "@/lib/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useDayLog } from "./dayLog";
import { type Chip, hourIn, quickChips, timeIn } from "./today";

/** The device clock, ticking each minute, so the chips follow the hour. */
function useNow(): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 60_000);
    return () => clearInterval(timer);
  }, []);
  return now;
}

const chipClass =
  "inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-full border border-line-strong bg-card px-3 text-xs font-semibold text-ink transition-[background-color,transform] active:scale-[0.98] disabled:opacity-60 [@media(hover:hover)]:hover:bg-cream";

// Quick-add chips above the Tell Koach bar (UI-10), which Today mounts into
// the dock: steps at any time, the usual breakfast and Weigh in in the
// morning, and "How was today?" in the evening, each in one tap from opening
// the app (NFR-1). They read nothing of their own: today's log and the usual
// meals are Today's reads, shared. The camera for a meal photo sits on the bar
// itself (T20), beside these.
export function QuickChips({ today, zone, units }: { today: string; zone: string; units: Units }) {
  const now = useNow();
  const log = useDayLog(today);
  const offDays = useOffDays(today, today);
  // Without the usual meals only the breakfast chip waits; the Food card says
  // when they fail to load.
  const usual = useQuery(usualMealsQuery);
  const [open, setOpen] = useState<Chip | null>(null);
  const breakfast = useRecordBreakfast(today, zone);
  // Today's log says when today's log fails to load.
  if (!log.data) return null;
  const chips = quickChips({
    hour: hourIn(zone, now),
    today: log.data.entries,
    usualMeals: usual.data?.usual_meals ?? [],
    usualBreakfastId: usual.data?.usual_breakfast_id,
    // Until today's off day reads (Today's plan says when it fails), the chips that ask wait.
    offDay: offDays.data?.has(today) ?? true,
  });
  return (
    <>
      {/* A failure says so above the row, where it is never scrolled out of view (NFR-3). */}
      {breakfast.isError && (
        <p role="alert" className="px-1 pt-1 text-xs font-semibold text-danger">
          Your breakfast wasn't saved. Tap it again.
        </p>
      )}
      <fieldset
        aria-label="Quick add"
        className="-mx-1 flex min-w-0 gap-2 overflow-x-auto px-1 pt-1 pb-2.5 [scrollbar-width:none]"
      >
        {chips.map((chip) =>
          chip.id === "breakfast" ? (
            <button
              key={chip.id}
              type="button"
              disabled={breakfast.isPending}
              onClick={() => breakfast.mutate(chip.meal)}
              aria-label={`Record your usual breakfast, ${chip.meal.name}`}
              className={chipClass}
            >
              <Dot />
              {chip.meal.name}
            </button>
          ) : (
            <button key={chip.id} type="button" onClick={() => setOpen(chip)} className={chipClass}>
              <Dot />
              {chip.id === "weigh"
                ? "Weigh in"
                : chip.id === "reflect"
                  ? "How was today?"
                  : chip.entry
                    ? `Steps · ${formatValue(chip.entry, units).replace(/ steps$/, "")}`
                    : "Add steps"}
            </button>
          ),
        )}
      </fieldset>
      {open?.id === "steps" && (
        <MeasurementSheet
          key={open.entry?.id ?? "steps"}
          date={today}
          units={units}
          entry={open.entry}
          kind="steps"
          onClose={() => setOpen(null)}
        />
      )}
      {open?.id === "weigh" && <WeighIn date={today} units={units} onClose={() => setOpen(null)} />}
      {open?.id === "reflect" && (
        <ReflectionSheet
          date={today}
          time={timeIn(zone)}
          title="How was today?"
          onClose={() => setOpen(null)}
        />
      )}
    </>
  );
}

function Dot() {
  return <span className="size-1.5 shrink-0 rounded-full bg-pine" aria-hidden="true" />;
}

// Weigh in, with the last weight as a grey guide that is never recorded unless
// typed (UI-10). It reads the year's body weights as You does, under the same
// key, only once the sheet opens, so opening Today never waits for it.
function WeighIn({ date, units, onClose }: { date: string; units: Units; onClose: () => void }) {
  const weights = useQuery(bodyWeightsQuery(date));
  const last = weights.data?.find((e) => e.measurement?.value != null)?.measurement?.value;
  const guide =
    last == null ? undefined : `Last: ${displayNumber(last, unitFor("body_weight", units))}`;
  return (
    <MeasurementSheet
      date={date}
      units={units}
      kind="body_weight"
      guide={guide}
      onClose={onClose}
    />
  );
}

// The usual breakfast in one tap, with its own portions and marks (FOOD-4). The
// tap's entry ID and time are kept until it succeeds, so a retried tap records
// the meal once (constitution 3.4).
function useRecordBreakfast(date: string, zone: string) {
  const queryClient = useQueryClient();
  const attempt = useRef<{ id: string; time: string } | null>(null);
  return useMutation({
    mutationFn: (meal: UsualMeal) => {
      attempt.current ??= { id: crypto.randomUUID(), time: `${timeIn(zone)}:00` };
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
    onSuccess: async () => {
      attempt.current = null;
      await queryClient.invalidateQueries({ queryKey: ["entries"] });
    },
  });
}
