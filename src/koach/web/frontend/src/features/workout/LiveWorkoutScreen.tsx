import type { Goal } from "@/features/season/format";
import { FinishSheet } from "@/features/today/FinishSheet";
import { focusOf, progressOf } from "@/features/today/planText";
import { type Exercise, type RecordedSet, activityLabel } from "@/features/training/training";
import { ApiError, apiFetch } from "@/lib/api";
import {
  FailureNote,
  Icon,
  Sheet,
  card,
  ghostButton,
  inputClass,
  primaryButton,
  toast,
} from "@/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";
import { ExerciseLog, type RowActions } from "./ExerciseLog";
import { type Rest, WorkoutBar } from "./WorkoutBar";
import {
  type Added,
  type Draft,
  IN_PROGRESS,
  type LiveSetIn,
  type LiveWorkout,
  type Row,
  type SetType,
  blocks,
  elapsed,
  optimistic,
  recorded,
  resend,
  setToSend,
  shown,
} from "./live";

/**
 * The live workout (T74), each exercise a logbook table: a row per set,
 * warm-ups first, pre-filled grey from the plan beside what was done last
 * time, a tick per set that saves at once, every value editable in place,
 * honey where a value differs from the plan, a prompt when the plan gives a
 * range, a rest timer from the set's rest, History per exercise, + Warm-up,
 * + Set, + Add exercise, and Finish. The workout lives on the server, so a reload or
 * another device opens it where it was; Koach stays a tap away.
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
  // Each exercise shows the goal on it, not only the plan's focus goal.
  const season = useQuery({
    queryKey: ["season", "current", "workout"],
    enabled: !!workout,
    queryFn: () => apiFetch("/api/seasons/current"),
  });
  const statuses = useQuery({
    queryKey: ["entries", "goal-status", "workout"],
    enabled: !!workout,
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
        toast(message);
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
  // The kind chosen for a row not yet ticked; a ticked set keeps its own.
  const [kinds, setKinds] = useState(new Map<string, SetType>());
  // Planned sets removed from today's session: the plan keeps them. Their
  // target IDs (no values) last the tab's session, so a reload keeps them out.
  const skipKey = `koach.workout.${workout.session.id}.skipped`;
  const [skipped, setSkipped] = useState(() => {
    try {
      return new Set<string>(JSON.parse(sessionStorage.getItem(skipKey) ?? "[]"));
    } catch {
      return new Set<string>();
    }
  });
  useEffect(() => {
    try {
      sessionStorage.setItem(skipKey, JSON.stringify([...skipped]));
    } catch {
      // Private browsing: it lasts until the screen closes.
    }
  }, [skipKey, skipped]);
  // The last removal, undone in place while its bar shows.
  const [undo, setUndo] = useState<{ text: string; run: () => void; at: number } | null>(null);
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
    if (!undo) return;
    const t = setTimeout(() => setUndo((u) => (u === undo ? null : u)), 6000);
    return () => clearTimeout(t);
  }, [undo]);
  useEffect(() => {
    if (!saved) return;
    const t = setTimeout(() => setSaved(0), 1200);
    return () => clearTimeout(t);
  }, [saved]);

  const shownBlocks = blocks(workout, added, idFor, kinds, skipped);
  const rows = shownBlocks.flatMap((block) => block.rows);
  const blockOf = (row: Row) => shownBlocks.find((b) => b.exerciseId === row.exerciseId);
  const nameOf = (id: string) => library.get(id)?.name ?? "Exercise";
  const label = (row: Row) =>
    `${nameOf(row.exerciseId)} ${row.warmUp ? `warm-up ${row.nth}` : `set ${row.label}`}`;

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
  // The person's note on an exercise today; it saves when its field is left.
  const saveNote = useMutation({
    mutationFn: ({ exerciseId, text }: { exerciseId: string; text: string }) =>
      apiFetch("/api/training-sessions/{entry_id}/exercise-notes/{exercise_id}", {
        method: "put",
        params: { entry_id: entryId, exercise_id: exerciseId },
        body: { note: text },
      }),
    onMutate: ({ exerciseId }) => fail(`note:${exerciseId}`, false),
    onSuccess: ({ note }, { exerciseId }) => {
      queryClient.setQueryData<{ workout: LiveWorkout | null }>(IN_PROGRESS, (old) => {
        if (!old?.workout) return old;
        const others = (old.workout.session.exercise_notes ?? []).filter(
          (n) => n.exercise_id !== exerciseId,
        );
        const notes = note ? [...others, { exercise_id: exerciseId, note }] : others;
        return {
          workout: { ...old.workout, session: { ...old.workout.session, exercise_notes: notes } },
        };
      });
      setSaved(Date.now());
    },
    onError: (_, { exerciseId }) => fail(`note:${exerciseId}`, true),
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
    const plan = shown(row, before, exercise, units, blockOf(row)?.last ?? null);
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
  };

  // A value changed on a ticked set saves when the field is left.
  const resave = (row: Row, before: Row | undefined, change?: Partial<Draft>) => {
    const draft = change ? { ...drafts.get(row.id), ...change } : drafts.get(row.id);
    if (!row.set || !draft) return;
    const exercise = library.get(row.exerciseId);
    // From what was recorded, so a resumed set keeps the values it has.
    const was = recorded(row.set, exercise, units);
    const found = setToSend(
      row,
      { load: draft.load ?? was.load, amount: draft.amount ?? was.amount },
      shown(row, before, exercise, units, blockOf(row)?.last ?? null),
      exercise,
      units,
    );
    if (!("body" in found)) return;
    // A load left alone keeps its stored kg exactly, not the figure read back.
    if (draft.load === undefined && row.set.load_kg != null)
      found.body.load = { value: row.set.load_kg, unit: "kg" };
    put.mutate({ id: row.id, body: found.body });
  };

  const setDraft = (id: string, change: Partial<Draft>) =>
    setDrafts((old) => {
      const next = new Map(old);
      next.set(id, { ...old.get(id), ...change });
      return next;
    });

  // A warm-up becomes a working set or back: a ticked set saves its new kind
  // with the values it has; one not yet ticked takes it when ticked.
  const flip = (row: Row) => {
    const kind: SetType = row.warmUp ? "working" : "warm_up";
    if (!row.set) {
      setKinds((old) => new Map(old).set(row.id, kind));
      return;
    }
    const exercise = library.get(row.exerciseId);
    const was = recorded(row.set, exercise, units);
    const found = setToSend(
      { ...row, warmUp: !row.warmUp },
      was,
      { ...was, range: false },
      exercise,
      units,
    );
    if (!("body" in found)) return;
    if (row.set.load_kg != null) found.body.load = { value: row.set.load_kg, unit: "kg" };
    put.mutate({ id: row.id, body: found.body });
  };

  // Removes rows from today's session: a ticked set is deleted on the server,
  // a planned one is skipped, an added one dropped. Undo puts each back, a
  // ticked set under its own ID with the values it had.
  const removeRows = (gone: Row[]) => {
    const targets = gone.flatMap((r) => (r.target ? [r.target.id] : []));
    const ids = new Set(gone.map((r) => r.id));
    const dropped = added.filter((a) => ids.has(a.id));
    const ticked = gone.flatMap((r) => (r.set ? [{ set: r.set, position: r.position }] : []));
    setSkipped((old) => new Set([...old, ...targets]));
    setAdded((old) => old.filter((a) => !ids.has(a.id)));
    for (const { set } of ticked) remove.mutate(set);
    setRest(null);
    return () => {
      setSkipped((old) => new Set([...old].filter((t) => !targets.includes(t))));
      setAdded((old) => [...old, ...dropped]);
      for (const { set, position } of ticked)
        put.mutate({ id: set.id, body: resend(set, position) });
    };
  };

  const actions: RowActions = {
    tick,
    flip,
    remove: (row) =>
      setUndo({ text: `${label(row)} removed`, run: removeRows([row]), at: Date.now() }),
    removeExercise: (block) =>
      setUndo({
        text: `${nameOf(block.exerciseId)} removed from today`,
        run: removeRows(block.rows),
        at: Date.now(),
      }),
    draft: (row, change) => {
      setDraft(row.id, change);
      if (change.amount !== undefined && ask?.startsWith(`${row.id}:`)) setAsk(null);
    },
    resave: (row, before) => resave(row, before),
    note: (exerciseId, text) => saveNote.mutate({ exerciseId, text }),
    add: (exerciseId, warmUp) => {
      const id = crypto.randomUUID();
      if (warmUp) setKinds((old) => new Map(old).set(id, "warm_up"));
      setAdded([...added, { id, exerciseId }]);
    },
  };

  // The goal each exercise is for; the plan's focus goal leads only when no
  // exercise here shows it.
  const goalFor = (exerciseId: string) => goals.find((g) => g.exercise_id === exerciseId) ?? null;
  const focus = plan ? focusOf(plan, goals, statuses, library, units) : null;
  const focusShown =
    !!focus && shownBlocks.some((b) => goalFor(b.exerciseId)?.id === focus.goal.id);
  const day = new Date(`${workout.session.local_date}T12:00:00Z`).toLocaleDateString("en-GB", {
    timeZone: "UTC",
    weekday: "short",
    day: "numeric",
    month: "short",
  });

  const next = rows.find((r) => !r.set) ?? null;

  return (
    <div className="space-y-4 pb-28 [container-type:inline-size] md:mx-auto md:max-w-5xl md:pb-6">
      <header className="sticky top-0 z-10 -mx-4 flex items-center gap-1 bg-cream/95 py-1 pr-2 pl-1 backdrop-blur">
        <Link
          to="/today"
          aria-label="Back to Today, the workout keeps going"
          className="grid size-11 shrink-0 place-items-center rounded-full text-ink active:bg-cream-deep [@media(hover:hover)]:hover:bg-cream-deep"
        >
          <Icon name="left" className="size-6" />
        </Link>
        <div className="min-w-0 flex-1">
          <h1 className="truncate font-display text-xl leading-7 font-medium">{name}</h1>
          <p className="text-sm text-muted tabular-nums">
            <span aria-label="Time since start">
              {workout.session.started_at ? elapsed(workout.session.started_at, now) : "0:00"}
            </span>
            {" · "}
            <span aria-live="polite" className={saved ? "font-semibold text-pine-strong" : ""}>
              {saved ? "Saved" : plan ? `From plan · ${day}` : `Started · ${day}`}
            </span>
          </p>
        </div>
        <button
          type="button"
          disabled={review.isPending}
          onClick={() => {
            setRest(null);
            review.mutate();
          }}
          className={next ? ghostButton : primaryButton}
        >
          Finish
        </button>
      </header>

      {focus && !focusShown && (
        <p className="rounded-2xl bg-pine-soft px-3.5 py-2.5 text-sm text-pine-strong">
          <span className="font-semibold">Focus: {focus.goal.title}</span>
          <span className="text-ink">
            {" · best "}
            <span className="tabular-nums">{focus.best}</span>
            {" · "}
            <span className="tabular-nums">{focus.gap}</span>
          </span>
          {focus.today && <span className="block text-muted">Today: {focus.today}</span>}
        </p>
      )}

      {shownBlocks.length === 0 && (
        <article className={`${card} space-y-1`}>
          <p className="font-display text-2xl font-medium">Nothing to do yet</p>
          <p className="text-sm text-muted">Add an exercise to start.</p>
        </article>
      )}
      {shownBlocks.map((block) => {
        const goal = goalFor(block.exerciseId);
        return (
          <ExerciseLog
            key={block.exerciseId}
            block={block}
            exercise={library.get(block.exerciseId)}
            units={units}
            goal={goal}
            progress={goal ? progressOf(goal, statuses, units) : null}
            drafts={drafts}
            asking={ask}
            failed={failed}
            actions={actions}
            note={
              workout.session.exercise_notes?.find((n) => n.exercise_id === block.exerciseId)
                ?.note ?? ""
            }
          />
        );
      })}

      <div className="flex items-center justify-between">
        <button type="button" onClick={() => setPicking(true)} className={`${ghostButton} -ml-2.5`}>
          <Icon name="plus" /> Add exercise
        </button>
        <button
          type="button"
          onClick={() => setDiscarding(true)}
          className="tap-44 min-h-10 px-2.5 text-sm font-semibold text-muted"
        >
          Discard workout
        </button>
      </div>
      {review.isError && (
        <FailureNote>Koach couldn't load the workout to finish it. Try again.</FailureNote>
      )}

      {undo && (
        <output className="fixed inset-x-4 bottom-[calc(4.75rem+var(--safe-bottom))] z-30 mx-auto flex max-w-lg items-center gap-2 rounded-2xl bg-ink py-1.5 pr-1.5 pl-4 text-sm text-card shadow-dock md:bottom-24">
          <span className="min-w-0 flex-1 truncate">{undo.text}</span>
          <button
            type="button"
            onClick={() => {
              undo.run();
              setUndo(null);
            }}
            className="tap-44 min-h-10 rounded-xl px-3 font-semibold text-pine-soft active:scale-95"
          >
            Undo
          </button>
        </output>
      )}

      <WorkoutBar
        rest={rest}
        now={now}
        restAfter={next?.target?.rest_seconds ?? null}
        nextLabel={next ? label(next) : null}
        onRest={setRest}
      />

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
        <Sheet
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
        </Sheet>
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
    <Sheet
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
    </Sheet>
  );
}
