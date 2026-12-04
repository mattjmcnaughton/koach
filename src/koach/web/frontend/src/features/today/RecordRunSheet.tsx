import { clock } from "@/features/season/format";
import type { Exercise, Units } from "@/features/training/training";
import { changeLink } from "@/features/week/PlanRows";
import type { PlanItem } from "@/features/week/plans";
import { ApiError, apiFetch } from "@/lib/api";
import type { components } from "@/lib/api.gen";
import { FailureNote, Icon, Sheet, inputClass } from "@/ui";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import {
  type PlanRecording,
  distanceText,
  isSegments,
  offPace,
  paceClock,
  paceRange,
  paceUnit,
  parseClock,
  segmentPace,
  targetAmount,
} from "./planText";
import { SPLIT, splitPaces, steadyTarget, typedSplits, wholeSplits } from "./splits";

type Change = components["schemas"]["PlanSetChangeIn"];

const LABELS: Record<string, string> = {
  warm_up: "Warm-up",
  rep: "Rep",
  jog: "Jog",
  cool_down: "Cool-down",
};

const METRES_PER_MILE = 1609.344;

/** A distance typed in the person's unit, in metres; null when blank or not a number. */
function typedMetres(text: string, units: Units): number | null {
  const value = Number(text.trim());
  if (!text.trim() || !(value > 0)) return null;
  return units === "us" ? value * METRES_PER_MILE : value * 1000;
}

/**
 * Record run (T73): a run recorded after the fact, one row per segment of the
 * plan, each pre-filled with what was planned in grey. Type a time or a
 * distance and the pace shows; a segment outside its target pace turns honey.
 * With no segments planned, one row for the whole run. Finish records it from
 * the plan with only what was typed as changes, so an untyped time stays
 * unknown (constitution 1.1), and hands the result to Finish.
 *
 * Mile splits sit under the segments, one row per mile with its time, a
 * shorter last one given its distance. A steady run (one rep with a pace
 * range) starts with a row per whole mile of the plan, and a mile slower than
 * its range turns honey, as the server judges it. When a steady run's splits
 * cover its distance and its own time is blank, their sum is its time.
 */
export function RecordRunSheet({
  item,
  units,
  library,
  onClose,
  onRecorded,
}: {
  item: PlanItem;
  units: Units;
  library: Map<string, Exercise>;
  onClose: () => void;
  onRecorded: (found: PlanRecording) => void;
}) {
  const workout = item.workout;
  const run = workout?.exercises.find((e) => isSegments(library.get(e.exercise_id)));
  const segments = run?.sets ?? [];
  const rows = segments.length ? segments.length : 1;
  const [times, setTimes] = useState<string[]>(() => Array(rows).fill(""));
  const [distances, setDistances] = useState<string[]>(() => Array(rows).fill(""));
  // Chosen when the sheet opens, so Finish again after a lost answer records once.
  const [id] = useState(() => crypto.randomUUID());
  const unit = units === "us" ? "mi" : "km";
  let repCount = 0;
  const steady = steadyTarget(workout, library);
  const [splitTimes, setSplitTimes] = useState<string[]>(() =>
    Array(steady ? wholeSplits(Number(steady.distance_m)) : 0).fill(""),
  );
  const [splitDistances, setSplitDistances] = useState<string[]>(() => splitTimes.map(() => ""));
  const typed = typedSplits(
    splitTimes.map((t) => parseClock(t)),
    splitDistances,
  );
  const splitMetres = (i: number) =>
    (Number(splitDistances[i]?.trim() || SPLIT.length) || 0) *
    (SPLIT.metres / Number(SPLIT.length));
  const splitTotal = {
    seconds: typed.splits.reduce((sum, s) => sum + s.duration_seconds, 0),
    metres: typed.splits.reduce((sum, _, i) => sum + splitMetres(i), 0),
  };
  const average = segmentPace(splitTotal.seconds, splitTotal.metres);
  const paces = splitPaces(
    splitTimes.map((t, i) => ({
      duration_seconds: parseClock(t),
      distance_m: splitMetres(i),
    })),
    steady,
  );

  const bad = times.findIndex((t) => t.trim() !== "" && parseClock(t) == null);
  const badSplit =
    typed.bad >= 0
      ? typed.bad
      : splitTimes.findIndex((t) => t.trim() !== "" && parseClock(t) == null);
  const record = useMutation({
    mutationFn: () => {
      const changes: Change[] = [];
      let whole: { duration_seconds?: number; distance?: { value: string; unit: "mi" | "km" } } =
        {};
      if (run) {
        segments.forEach((_, i) => {
          const seconds = parseClock(times[i]);
          const metres = typedMetres(distances[i], units);
          if (seconds == null && metres == null) return;
          const change: Change = {
            exercise_id: run.exercise_id,
            set: i + 1,
            remove: false,
            set_type: segments[i].set_type,
          };
          if (seconds != null) change.duration_seconds = seconds;
          if (metres != null) change.distance = { value: distances[i].trim(), unit };
          changes.push(change);
        });
        // A steady run's splits that cover its distance give its time.
        const rep = segments.findIndex((t) => t === steady);
        if (
          rep >= 0 &&
          parseClock(times[rep]) == null &&
          // Only for the planned distance: a typed one isn't what the splits ran.
          !distances[rep].trim() &&
          typed.splits.length &&
          Math.abs(splitTotal.metres - Number(steady?.distance_m)) < 1
        ) {
          const given = changes.find((c) => c.set === rep + 1);
          if (given) given.duration_seconds = splitTotal.seconds;
          else
            changes.push({
              exercise_id: run.exercise_id,
              set: rep + 1,
              remove: false,
              set_type: segments[rep].set_type,
              duration_seconds: splitTotal.seconds,
            });
        }
      } else {
        const seconds = parseClock(times[0]);
        whole = {
          ...(seconds != null ? { duration_seconds: seconds } : {}),
          ...(typedMetres(distances[0], units) != null
            ? { distance: { value: distances[0].trim(), unit } }
            : {}),
        };
      }
      return apiFetch("/api/planned-workouts/{plan_item_id}/record", {
        method: "post",
        params: { plan_item_id: item.id },
        body: { id, changes, splits: typed.splits, ...whole },
      });
    },
    onSuccess: onRecorded,
  });

  const set = (list: string[], i: number, value: string) =>
    list.map((v, j) => (j === i ? value : v));

  return (
    <Sheet
      title={`Record ${workout?.name ?? "run"}`}
      busy={record.isPending}
      onClose={onClose}
      onSubmit={() => bad < 0 && badSplit < 0 && record.mutate()}
      submitLabel={record.isPending ? "Saving…" : record.isError ? "Finish again" : "Finish"}
    >
      <p className="text-sm text-muted">
        Type a time, a distance or both. What you leave blank stays as planned, and an untyped time
        stays unknown.
      </p>
      <ol aria-label="Segments" className="space-y-2">
        {Array.from({ length: rows }, (_, i) => {
          const target = segments[i];
          const seconds = parseClock(times[i]);
          const metres =
            typedMetres(distances[i], units) ??
            (target?.distance_m != null ? Number(target.distance_m) : null);
          const pace = segmentPace(seconds, metres);
          const off = offPace(pace, target);
          const label = target?.label ? LABELS[target.label] : target ? "Segment" : "Run";
          const n = target?.label === "rep" ? ++repCount : null;
          const range = target ? paceRange(target, units) : null;
          return (
            <li
              // biome-ignore lint/suspicious/noArrayIndexKey: segments are the plan's, in order
              key={i}
              data-off-pace={off || undefined}
              className={`rounded-2xl p-3 transition-colors duration-200 ${off ? "bg-honey-soft" : "bg-cream"}`}
            >
              <div className="flex items-baseline justify-between gap-2">
                <span className="text-sm font-semibold">
                  {label}
                  {n ? ` ${n}` : ""}
                </span>
                <span className="text-xs text-muted">
                  {target ? `plan ${targetAmount(target, units)}${range ? ` @ ${range}` : ""}` : ""}
                </span>
              </div>
              <div className="mt-2 grid grid-cols-[1fr_1fr_auto] items-center gap-2">
                <input
                  aria-label={`${label}${n ? ` ${n}` : ""} time`}
                  inputMode="numeric"
                  className={`${inputClass} text-center tabular-nums ${off ? "border-honey text-honey" : ""}`}
                  placeholder={
                    target?.duration_seconds != null ? clock(target.duration_seconds) : "m:ss"
                  }
                  value={times[i]}
                  onChange={(e) => setTimes(set(times, i, e.target.value))}
                />
                <input
                  aria-label={`${label}${n ? ` ${n}` : ""} distance, ${unit}`}
                  inputMode="decimal"
                  className={`${inputClass} text-center tabular-nums`}
                  // In the unit the input reads, so typing what it shows is the plan.
                  placeholder={
                    target?.distance_m != null
                      ? String(
                          Math.round(
                            (Number(target.distance_m) /
                              (units === "us" ? METRES_PER_MILE : 1000)) *
                              100,
                          ) / 100,
                        )
                      : unit
                  }
                  value={distances[i]}
                  onChange={(e) => setDistances(set(distances, i, e.target.value))}
                />
                <span
                  className={`w-16 text-right text-sm font-semibold tabular-nums ${off ? "text-honey" : pace ? "text-ink" : "text-faint"}`}
                >
                  {pace ? `${paceClock(pace, units)}${paceUnit(units)}` : "–"}
                </span>
              </div>
            </li>
          );
        })}
      </ol>
      <section aria-label={`${SPLIT.name} splits`} className="space-y-2">
        <div className="flex items-baseline justify-between gap-2">
          <h3 className="text-sm font-semibold">{SPLIT.name} splits</h3>
          {typed.splits.length > 0 && (
            <span className="text-xs text-muted tabular-nums">
              {distanceText(splitTotal.metres, units)} in {clock(splitTotal.seconds)}
              {average != null && ` · ${paceClock(average, units)}${paceUnit(units)} average`}
            </span>
          )}
        </div>
        {splitTimes.length > 0 && (
          <ol className="space-y-1.5">
            {splitTimes.map((time, i) => {
              const { pace, off } = paces[i];
              const known = parseClock(time) != null;
              const name = `${SPLIT.name} ${i + 1}`;
              return (
                <li
                  // biome-ignore lint/suspicious/noArrayIndexKey: splits are in order
                  key={i}
                  data-off-pace={off || undefined}
                  className={`grid grid-cols-[3.75rem_1fr_4.5rem_4rem] items-center gap-2 rounded-xl px-2 py-1 transition-colors duration-200 ${off ? "bg-honey-soft" : "bg-cream"}`}
                >
                  <span className="text-sm font-semibold">{name}</span>
                  <input
                    aria-label={`${name} time`}
                    inputMode="numeric"
                    className={`${inputClass} text-center tabular-nums ${off ? "border-honey text-honey" : ""}`}
                    placeholder="m:ss"
                    value={time}
                    onChange={(e) => setSplitTimes(set(splitTimes, i, e.target.value))}
                  />
                  <input
                    aria-label={`${name} distance, ${SPLIT.unit}`}
                    inputMode="decimal"
                    className={`${inputClass} px-1 text-center tabular-nums`}
                    placeholder={SPLIT.length}
                    value={splitDistances[i]}
                    onChange={(e) => setSplitDistances(set(splitDistances, i, e.target.value))}
                  />
                  <span
                    className={`text-right text-sm font-semibold tabular-nums ${off ? "text-honey" : known ? "text-ink" : "text-faint"}`}
                  >
                    {known && pace ? paceClock(pace, units) : "–"}
                  </span>
                </li>
              );
            })}
          </ol>
        )}
        <div className="flex items-center justify-between gap-2">
          <button
            type="button"
            className={changeLink}
            onClick={() => {
              setSplitTimes([...splitTimes, ""]);
              setSplitDistances([...splitDistances, ""]);
            }}
          >
            <Icon name="plus" /> Add {SPLIT.name.toLowerCase()}
          </button>
          {splitTimes.length > 0 && (
            <button
              type="button"
              className={changeLink}
              onClick={() => {
                setSplitTimes(splitTimes.slice(0, -1));
                setSplitDistances(splitDistances.slice(0, -1));
              }}
            >
              Remove last
            </button>
          )}
        </div>
        {splitTimes.length > 0 && (
          <p className="text-xs text-muted">
            A shorter last split: give its distance, such as 0.2. Paces are per{" "}
            {units === "us" ? "mile" : "km"}.
          </p>
        )}
      </section>
      {bad >= 0 && <FailureNote>Give a time as m:ss, such as 7:38.</FailureNote>}
      {badSplit >= 0 && (
        <FailureNote>
          Give {SPLIT.name.toLowerCase()} {badSplit + 1} a time as m:ss and a distance above 0, or
          leave the splits after it blank.
        </FailureNote>
      )}
      {record.isError && (
        <FailureNote>
          {record.error instanceof ApiError && record.error.code === "plan_item_recorded"
            ? "This run is already recorded. Close this to see it."
            : "That didn't reach Koach. What you typed is still here; Finish again."}
        </FailureNote>
      )}
    </Sheet>
  );
}
