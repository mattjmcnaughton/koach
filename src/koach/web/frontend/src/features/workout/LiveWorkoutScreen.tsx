import { FailureNote, FoodDialog, inputClass, primaryButton } from "@/features/food/FoodDialog";
import type { Goal } from "@/features/season/format";
import { FinishSheet } from "@/features/today/FinishSheet";
import { focusOf } from "@/features/today/planText";
import { type Exercise, type RecordedSet, activityLabel } from "@/features/training/training";
import { ApiError, apiFetch } from "@/lib/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";
import {
  type Added,
  IN_PROGRESS,
  type LiveSetIn,
  type LiveWorkout,
  type Row,
  blocks,
  differs,
  elapsed,
  lastText,
  optimistic,
  recorded,
  setToSend,
  shown,
} from "./live";

/** Today shows this once Finish saves and the screen goes back (T74). */
export const finished: { message: string | null } = { message: null };

/** What was typed in a row; a field never typed is absent, not blank. */
type Draft = { load?: string; amount?: string };
type Rest = { endsAt: number; next: string | null };

const cell =
  "h-10 w-full rounded-xl border-0 bg-cream text-center text-base font-semibold tabular-nums text-ink outline-none placeholder:font-medium placeholder:text-faint/70 focus:ring-2 transition-colors duration-200";
const changed = "bg-honey-soft text-honey ring-1 ring-inset ring-honey/40";
const asking = "ring-2 ring-honey focus:ring-honey";
const typing = "focus:ring-pine";

/**
 * The live workout (T74), as in the prototype: each exercise's sets
 * pre-filled grey from the plan with what was done last time, a tick per set
 * that saves at once, honey where a value differs from the plan, a prompt
 * when the plan gives a range, a rest timer from the set's rest, + Add set,
 * + Add exercise, and Finish. The workout lives on the server, so a reload or
 * another device opens it where it was; Tell Koach stays docked below.
 */
export function LiveWorkoutScreen() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => apiFetch("/api/profile") });
  const live = useQuery({
    queryKey: IN_PROGRESS,
    queryFn: () => apiFetch("/api/training-sessions/in-progress"),
  });
  const library = useQuery({ queryKey: ["exercises"], queryFn: () => apiFetch("/api/exercises") });
  const workout = live.data?.workout ?? null;
  const focusGoal = workout?.plan_item?.workout?.focus_goal_id ?? null;
  const season = useQuery({
    queryKey: ["season", "current", "workout"],
    enabled: !!focusGoal,
    queryFn: () => apiFetch("/api/seasons/current"),
  });
  const statuses = useQuery({
    queryKey: ["entries", "goal-status", "workout"],
    enabled: !!focusGoal,
    queryFn: () => apiFetch("/api/goal-status"),
  });

  if (live.isError || profile.isError) {
    return (
      <section role="alert" className="rounded-3xl bg-danger-soft p-4 text-sm text-danger">
        <p>Koach couldn't load your workout.</p>
        <button
          type="button"
          onClick={() => live.refetch()}
          className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
        >
          Load again
        </button>
      </section>
    );
  }
  if (!live.data || !profile.data || !library.data) {
    return <p className="pt-4 text-sm text-muted">Loading your workout…</p>;
  }
  if (!workout) {
    return (
      <section className="mt-4 rounded-3xl bg-pine-soft p-4">
        <p className="font-display text-xl font-semibold text-pine-strong">
          No workout in progress
        </p>
        <p className="text-sm text-pine-strong">Start one from a planned workout on Today.</p>
        <Link to="/today" className={`${primaryButton} mt-3`}>
          Back to Today
        </Link>
      </section>
    );
  }
  return (
    <Live
      key={workout.session.id}
      workout={workout}
      units={profile.data.units}
      library={new Map(library.data.exercises.map((e) => [e.id, e]))}
      goals={(season.data?.current?.goals ?? []).map((g) => g.goal)}
      statuses={statuses.data?.goals ?? []}
      onDone={async (message) => {
        finished.message = message;
        await queryClient.invalidateQueries({ queryKey: ["entries"] });
        navigate({ to: "/today" });
      }}
    />
  );
}

function Live({
  workout,
  units,
  library,
  goals,
  statuses,
  onDone,
}: {
  workout: LiveWorkout;
  units: "us" | "metric";
  library: Map<string, Exercise>;
  goals: Goal[];
  statuses: Parameters<typeof focusOf>[2];
  onDone: (message: string) => void;
}) {
  const queryClient = useQueryClient();
  const entryId = workout.session.id;
  const plan = workout.plan_item?.workout ?? null;
  const name = plan?.name ?? activityLabel(workout.session.activity_type);
  const [drafts, setDrafts] = useState(new Map<string, Draft>());
  const [added, setAdded] = useState<Added[]>([]);
  const [failed, setFailed] = useState(new Set<string>());
  const [ask, setAsk] = useState<string | null>(null);
  const [rest, setRest] = useState<Rest | null>(null);
  const [saved, setSaved] = useState(0);
  const [now, setNow] = useState(Date.now());
  const [finishing, setFinishing] = useState<LiveWorkout | null>(null);
  const [picking, setPicking] = useState(false);
  const [discarding, setDiscarding] = useState(false);
  const ids = useRef(new Map<string, string>());
  const idFor = (targetId: string) => {
    let id = ids.current.get(targetId);
    if (!id) {
      id = crypto.randomUUID();
      ids.current.set(targetId, id);
    }
    return id;
  };
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);
  useEffect(() => {
    if (rest && now >= rest.endsAt) {
      setRest(null);
      navigator.vibrate?.(200);
    }
  }, [now, rest]);
  useEffect(() => {
    if (!saved) return;
    const t = setTimeout(() => setSaved(0), 1200);
    return () => clearTimeout(t);
  }, [saved]);

  const shownBlocks = blocks(workout, added, idFor);
  const rows = shownBlocks.flatMap((b) => b.rows);
  const current = rows.find((r) => !r.set)?.id ?? null;
  const label = (row: Row) =>
    `${library.get(row.exerciseId)?.name ?? "Exercise"} ${row.label === "W" ? "warm-up" : `set ${row.label}`}`;

  const write = (update: (sets: RecordedSet[]) => RecordedSet[]) =>
    queryClient.setQueryData<{ workout: LiveWorkout | null }>(IN_PROGRESS, (old) =>
      old?.workout
        ? {
            workout: {
              ...old.workout,
              session: { ...old.workout.session, sets: update(old.workout.session.sets) },
            },
          }
        : old,
    );
  const fail = (id: string, on: boolean) =>
    setFailed((old) => {
      const next = new Set(old);
      if (on) next.add(id);
      else next.delete(id);
      return next;
    });

  // A set's PUT still on its way: an untick waits for it, so the DELETE
  // can't reach the server first and leave the set recorded.
  const saving = useRef(new Map<string, Promise<unknown>>());
  const put = useMutation({
    mutationFn: ({ id, body }: { id: string; body: LiveSetIn }) => {
      const sent = apiFetch("/api/training-sessions/{entry_id}/sets/{set_id}", {
        method: "put",
        params: { entry_id: entryId, set_id: id },
        body,
      });
      saving.current.set(id, sent);
      return sent.finally(() => {
        if (saving.current.get(id) === sent) saving.current.delete(id);
      });
    },
    onMutate: async ({ id, body }) => {
      await queryClient.cancelQueries({ queryKey: IN_PROGRESS });
      fail(id, false);
      const shown = optimistic(id, body);
      let before: RecordedSet | undefined;
      write((sets) => {
        before = sets.find((s) => s.id === id);
        return before ? sets.map((s) => (s.id === id ? shown : s)) : [...sets, shown];
      });
      return { before };
    },
    onSuccess: (set, { id }) => {
      write((sets) => sets.map((s) => (s.id === id ? set : s)));
      setSaved(Date.now());
      // An exercise added here reads its last time once the server has a set
      // of it; read again when no other tick is on its way.
      const known = workout.last_time.some((l) => l.exercise_id === set.exercise_id);
      if (!known && queryClient.isMutating() <= 1) {
        queryClient.invalidateQueries({ queryKey: IN_PROGRESS });
      }
    },
    onError: (error, { id }, context) => {
      if (error instanceof ApiError && error.code === "workout_finished") {
        queryClient.invalidateQueries({ queryKey: IN_PROGRESS });
        return;
      }
      // An edit that failed leaves the set as the server still has it.
      const before = context?.before;
      write((sets) =>
        before ? sets.map((s) => (s.id === id ? before : s)) : sets.filter((s) => s.id !== id),
      );
      fail(id, true);
    },
  });
  const remove = useMutation({
    mutationFn: async (set: RecordedSet) => {
      await saving.current.get(set.id)?.catch(() => undefined);
      return apiFetch("/api/training-sessions/{entry_id}/sets/{set_id}", {
        method: "delete",
        params: { entry_id: entryId, set_id: set.id },
      });
    },
    onMutate: async (set) => {
      await queryClient.cancelQueries({ queryKey: IN_PROGRESS });
      write((sets) => sets.filter((s) => s.id !== set.id));
    },
    onSuccess: () => setSaved(Date.now()),
    onError: (_, set) => {
      write((sets) => [...sets, set]);
      fail(set.id, true);
    },
  });
  const discard = useMutation({
    mutationFn: () =>
      apiFetch("/api/entries/{entry_id}", { method: "delete", params: { entry_id: entryId } }),
    onSuccess: async () => {
      queryClient.setQueryData(IN_PROGRESS, { workout: null });
      onDone(`${name} discarded`);
    },
  });
  const review = useMutation({
    mutationFn: () => apiFetch("/api/training-sessions/in-progress"),
    onSuccess: (found) => {
      queryClient.setQueryData(IN_PROGRESS, found);
      if (found.workout) setFinishing(found.workout);
    },
  });

  const tick = (row: Row, before: Row | undefined) => {
    if (row.set) {
      remove.mutate(row.set);
      return;
    }
    const exercise = library.get(row.exerciseId);
    const plan = shown(row, before, exercise, units);
    const draft = drafts.get(row.id);
    const found = setToSend(
      row,
      { load: draft?.load ?? "", amount: draft?.amount ?? "" },
      plan,
      exercise,
      units,
    );
    if ("ask" in found) {
      setAsk(`${row.id}:${found.ask}`);
      const input = document.getElementById(`${row.id}-${found.ask}`);
      input?.focus({ preventScroll: true });
      input?.scrollIntoView({ block: "center", behavior: "smooth" });
      return;
    }
    setAsk(null);
    put.mutate({ id: row.id, body: found.body });
    const next = rows.find((r) => !r.set && r.id !== row.id);
    const seconds = row.target?.rest_seconds;
    if (seconds && next) setRest({ endsAt: Date.now() + seconds * 1000, next: label(next) });
    else setRest(null);
    if (next) {
      requestAnimationFrame(() =>
        document
          .getElementById(`row-${next.id}`)
          ?.scrollIntoView({ block: "center", behavior: "smooth" }),
      );
    }
  };

  // A value changed on a ticked set saves when the field is left.
  const resave = (row: Row, before: Row | undefined) => {
    const draft = drafts.get(row.id);
    if (!row.set || !draft) return;
    const exercise = library.get(row.exerciseId);
    // From what was recorded, so a resumed set keeps the values it has.
    const was = recorded(row.set, exercise, units);
    const found = setToSend(
      row,
      { load: draft.load ?? was.load, amount: draft.amount ?? was.amount },
      shown(row, before, exercise, units),
      exercise,
      units,
    );
    if ("body" in found) put.mutate({ id: row.id, body: found.body });
  };

  const setDraft = (id: string, change: Partial<Draft>) =>
    setDrafts((old) => {
      const next = new Map(old);
      next.set(id, { ...old.get(id), ...change });
      return next;
    });

  const focus = plan ? focusOf(plan, goals, statuses, library, units) : null;
  const day = new Date(`${workout.session.local_date}T12:00:00Z`).toLocaleDateString("en-GB", {
    timeZone: "UTC",
    weekday: "short",
    day: "numeric",
    month: "short",
  });

  return (
    <div className="space-y-3 pb-24 md:mx-auto md:max-w-2xl">
      <header className="sticky top-0 z-10 -mx-4 flex items-center justify-between gap-3 bg-cream/95 px-4 pt-2 pb-2 backdrop-blur">
        <div className="min-w-0">
          <p className="text-xs text-muted">{plan ? `From plan · ${day}` : `Started · ${day}`}</p>
          <h1 className="truncate font-display text-2xl leading-tight font-semibold">{name}</h1>
        </div>
        <div className="flex shrink-0 items-center gap-3">
          <div className="text-right">
            <p
              className="text-sm font-semibold text-muted tabular-nums"
              aria-label="Time since start"
            >
              {workout.session.started_at ? elapsed(workout.session.started_at, now) : ""}
            </p>
            <p
              aria-live="polite"
              className={`text-2xs font-semibold text-pine-strong transition-opacity duration-200 ${saved ? "opacity-100" : "opacity-0"}`}
            >
              ✓ Saved
            </p>
          </div>
          <button
            type="button"
            disabled={review.isPending}
            onClick={() => {
              setRest(null);
              review.mutate();
            }}
            className={`${primaryButton} min-h-10 rounded-xl px-4`}
          >
            Finish
          </button>
        </div>
      </header>

      {focus && (
        <section
          aria-label="Focus"
          className="rounded-2xl bg-pine-soft px-3 py-2.5 text-pine-strong"
        >
          <p className="text-2xs font-bold tracking-wide uppercase">◎ Focus · {focus.goal.title}</p>
          <dl className="mt-1 grid grid-cols-[1fr_1fr_1.3fr] gap-1.5 text-2xs text-muted">
            <div>
              <dt>Best</dt>
              <dd className="text-base font-semibold text-ink tabular-nums">{focus.best}</dd>
            </div>
            <div>
              <dt>Gap</dt>
              <dd className="text-base font-semibold text-ink tabular-nums">{focus.gap}</dd>
            </div>
            <div>
              <dt>Today</dt>
              <dd className="text-base leading-tight font-semibold text-ink">
                {focus.today ?? "–"}
              </dd>
            </div>
          </dl>
        </section>
      )}

      {shownBlocks.map((block) => {
        const exercise = library.get(block.exerciseId);
        const measured = exercise?.measured_by ?? "reps";
        const loads = measured === "reps";
        const amountHead =
          measured === "time"
            ? "Time"
            : measured === "distance"
              ? units === "us"
                ? "mi"
                : "km"
              : "Reps";
        const isFocus = plan?.focus_goal_id != null && focus?.goal.exercise_id === block.exerciseId;
        return (
          <section
            key={block.exerciseId}
            aria-label={exercise?.name ?? "Exercise"}
            className="rounded-3xl bg-card px-2.5 pt-3 pb-1.5 shadow-soft"
          >
            <div className="mb-1.5 flex items-baseline justify-between gap-2 px-1">
              <h2 className="text-base font-semibold">
                {isFocus ? "◎ " : ""}
                {exercise?.name ?? "Exercise"}
              </h2>
              {!block.planned && <span className="text-xs text-faint">added</span>}
            </div>
            <div
              className="grid grid-cols-[1.5rem_minmax(0,1fr)_4rem_3.5rem_2.75rem] items-center gap-1.5 px-0.5 pb-1 text-2xs tracking-wide text-faint uppercase"
              aria-hidden="true"
            >
              <span className="text-center">Set</span>
              <span>Last time</span>
              <span className="text-center">{loads ? (exercise?.unit ?? "kg") : ""}</span>
              <span className="text-center">{amountHead}</span>
              <span />
            </div>
            <ul>
              {block.rows.map((row, i) => {
                const before = block.rows[i - 1];
                const plan = shown(row, before, exercise, units);
                const draft = drafts.get(row.id);
                const done = !!row.set;
                const values = row.set ? recorded(row.set, exercise, units) : null;
                const load = draft?.load ?? (values?.load || "");
                const amount = draft?.amount ?? (values?.amount || "");
                const loadChanged = differs(load, plan.load, false);
                const amountChanged = differs(amount, plan.amount, plan.range);
                return (
                  <li
                    key={row.id}
                    id={`row-${row.id}`}
                    className={`mb-1.5 rounded-xl transition-shadow duration-200 ${current === row.id ? "ring-2 ring-pine" : ""}`}
                  >
                    <div className="grid grid-cols-[1.5rem_minmax(0,1fr)_4rem_3.5rem_2.75rem] items-center gap-1.5 py-0.5">
                      <span className="text-center text-sm font-semibold text-muted">
                        {row.label}
                      </span>
                      <span className="truncate text-xs text-faint">
                        {lastText(block.last, row.number, exercise, units)}
                      </span>
                      {loads ? (
                        <input
                          id={`${row.id}-load`}
                          aria-label={`${label(row)} load`}
                          inputMode="decimal"
                          placeholder={plan.load}
                          value={load}
                          onChange={(e) => setDraft(row.id, { load: e.target.value })}
                          onBlur={() => resave(row, before)}
                          className={`${cell} ${loadChanged ? changed : done ? "bg-pine-soft" : ""} ${ask === `${row.id}:load` ? asking : typing}`}
                        />
                      ) : (
                        <span />
                      )}
                      <input
                        id={`${row.id}-amount`}
                        aria-label={`${label(row)} ${amountHead.toLowerCase()}`}
                        inputMode={measured === "reps" ? "numeric" : "decimal"}
                        placeholder={plan.amount}
                        value={amount}
                        onChange={(e) => {
                          setDraft(row.id, { amount: e.target.value });
                          if (ask?.startsWith(row.id)) setAsk(null);
                        }}
                        onBlur={() => resave(row, before)}
                        className={`${cell} ${amountChanged ? changed : done ? "bg-pine-soft" : ""} ${ask === `${row.id}:amount` ? asking : typing}`}
                      />
                      <button
                        type="button"
                        aria-label={done ? `Untick ${label(row)}` : `Tick ${label(row)}`}
                        aria-pressed={done}
                        onClick={() => tick(row, before)}
                        className={`flex h-10 items-center justify-center rounded-xl border-[1.5px] text-base font-bold transition-[background-color,border-color,color,transform] duration-150 active:scale-95 ${done ? "border-pine bg-pine text-white" : "border-edge bg-card text-faint"}`}
                      >
                        ✓
                      </button>
                    </div>
                    {ask === `${row.id}:amount` && (
                      <p className="px-8 pb-1 text-xs font-semibold text-honey">
                        {plan.range
                          ? `The plan says ${plan.amount}: how many did you do?`
                          : "Type what you did first."}
                      </p>
                    )}
                    {failed.has(row.id) && (
                      <p role="alert" className="px-8 pb-1 text-xs font-semibold text-danger">
                        Not saved. Tap ✓ to try again.
                      </p>
                    )}
                  </li>
                );
              })}
            </ul>
            <button
              type="button"
              onClick={() =>
                setAdded([...added, { id: crypto.randomUUID(), exerciseId: block.exerciseId }])
              }
              className="min-h-11 px-1 text-sm font-semibold text-pine-strong"
            >
              + Add set
            </button>
          </section>
        );
      })}

      <div className="flex items-center justify-between px-1">
        <button
          type="button"
          onClick={() => setPicking(true)}
          className="min-h-11 text-sm font-semibold text-pine-strong"
        >
          + Add exercise
        </button>
        <button
          type="button"
          onClick={() => setDiscarding(true)}
          className="min-h-11 text-sm font-semibold text-muted"
        >
          Discard workout
        </button>
      </div>
      {review.isError && (
        <FailureNote>Koach couldn't load the workout to finish it. Try again.</FailureNote>
      )}

      <div
        aria-live="polite"
        className={`fixed inset-x-3 bottom-[calc(var(--safe-bottom)+10.5rem)] z-20 mx-auto flex max-w-lg items-center justify-between gap-3 rounded-2xl bg-pine-strong px-4 py-2.5 text-white shadow-dock transition-[opacity,transform] duration-300 motion-reduce:transition-none md:bottom-28 ${rest ? "translate-y-0 opacity-100" : "pointer-events-none translate-y-5 opacity-0"}`}
      >
        <div>
          <p className="text-xs opacity-85">Rest{rest?.next ? ` · next: ${rest.next}` : ""}</p>
          <p className="text-2xl font-semibold tabular-nums" aria-label="Rest left">
            {rest ? elapsed(new Date(now).toISOString(), rest.endsAt) : "0:00"}
          </p>
        </div>
        <div className="flex gap-1.5">
          {(
            [
              ["−15", -15],
              ["+15", 15],
            ] as const
          ).map(([text, by]) => (
            <button
              key={text}
              type="button"
              tabIndex={rest ? 0 : -1}
              aria-label={by < 0 ? "15 seconds less rest" : "15 seconds more rest"}
              onClick={() => setRest((r) => (r ? { ...r, endsAt: r.endsAt + by * 1000 } : r))}
              className="min-h-10 rounded-xl bg-white/15 px-2.5 text-sm font-semibold"
            >
              {text}
            </button>
          ))}
          <button
            type="button"
            tabIndex={rest ? 0 : -1}
            onClick={() => setRest(null)}
            className="min-h-10 rounded-xl bg-white/15 px-2.5 text-sm font-semibold"
          >
            Skip
          </button>
        </div>
      </div>

      {picking && (
        <ExercisePicker
          library={[...library.values()]}
          onClose={() => setPicking(false)}
          onPick={(exercise) => {
            setPicking(false);
            setAdded([...added, { id: crypto.randomUUID(), exerciseId: exercise.id }]);
          }}
        />
      )}
      {discarding && (
        <FoodDialog
          title={`Discard ${name}?`}
          busy={discard.isPending}
          onClose={() => setDiscarding(false)}
          onSubmit={() => discard.mutate()}
          submitLabel={discard.isPending ? "Discarding…" : "Discard"}
          cancelLabel="Keep going"
        >
          <p className="text-sm text-muted">
            The sets ticked so far are deleted{plan ? ", and the plan stays unrecorded" : ""}.
          </p>
          {discard.isError && <FailureNote>Koach couldn't discard it. Try again.</FailureNote>}
        </FoodDialog>
      )}
      {finishing && (
        <FinishSheet
          live
          found={finishing}
          library={library}
          goals={goals}
          units={units}
          onClose={() => setFinishing(null)}
          onSaved={(message) => {
            setFinishing(null);
            queryClient.setQueryData(IN_PROGRESS, { workout: null });
            onDone(message);
          }}
        />
      )}
    </div>
  );
}

function ExercisePicker({
  library,
  onClose,
  onPick,
}: {
  library: Exercise[];
  onClose: () => void;
  onPick: (exercise: Exercise) => void;
}) {
  const [query, setQuery] = useState("");
  const found = library.filter((e) => e.name.toLowerCase().includes(query.trim().toLowerCase()));
  return (
    <FoodDialog
      title="Add exercise"
      busy={false}
      onClose={onClose}
      onSubmit={onClose}
      submitLabel=""
      closeOnly
    >
      <input
        aria-label="Find an exercise"
        placeholder="Find an exercise"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        className={inputClass}
      />
      <ul className="max-h-[50dvh] divide-y divide-line overflow-y-auto">
        {found.map((exercise) => (
          <li key={exercise.id}>
            <button
              type="button"
              onClick={() => onPick(exercise)}
              className="flex min-h-12 w-full items-center text-left text-base"
            >
              {exercise.name}
            </button>
          </li>
        ))}
      </ul>
    </FoodDialog>
  );
}
