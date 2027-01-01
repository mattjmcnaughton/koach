import { todayIn } from "@/features/log/measurements";
import { PlannedWorkoutSheet } from "@/features/programs/PlannedWorkoutSheet";
import { programMark } from "@/features/programs/programs";
import { TrainingSheet } from "@/features/training/TrainingSheet";
import { templateSummary } from "@/features/training/templates";
import {
  ACTIVITIES,
  type ActivityType,
  type Exercise,
  type Session,
  type Units,
  activityLabel,
  sessionDetail,
} from "@/features/training/training";
import { ApiError, apiFetch } from "@/lib/api";
import type { components } from "@/lib/api.gen";
import {
  FailureNote,
  Field,
  Icon,
  Sheet,
  dangerButton,
  inputClass,
  primaryButton,
  secondaryButton,
} from "@/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { longDate, shortDate } from "./dates";
import { OUTCOME_LABELS, OUTCOME_TONES, type OutcomeKind, type PlanItem, planTitle } from "./plans";

type OutcomeIn = components["schemas"]["OutcomeIn"];

const PILL =
  "inline-flex shrink-0 items-center rounded-full px-2.5 py-0.5 text-2xs font-semibold whitespace-nowrap";

/** An outcome is a filled pill; none is words, never a miss (design.md, A16). */
export function OutcomePill({ item, today }: { item: PlanItem; today: string }) {
  if (item.outcome) {
    return (
      <span className={`${PILL} ${OUTCOME_TONES[item.outcome.outcome]}`}>
        {OUTCOME_LABELS[item.outcome.outcome]}
      </span>
    );
  }
  // Still to come or still today, the ring before the title says so; a day
  // that has passed without a record says that in words.
  if (item.local_date >= today) return null;
  return <span className="shrink-0 text-xs whitespace-nowrap text-muted">Not recorded</span>;
}

/** What a plan item is, before its title: a check done in part or whole, a moon rest, a ring to do. */
function PlanMark({ item, today }: { item: PlanItem; today: string }) {
  const kind = item.outcome?.outcome;
  if (kind === "done" || kind === "partly_done") {
    return (
      <span
        aria-hidden="true"
        className="grid size-6 shrink-0 place-items-center rounded-full bg-pine text-on-pine"
      >
        <Icon name="check" className="size-4" />
      </span>
    );
  }
  // Still to come or today, it is "Planned" to a screen reader, as the pill was.
  const todo = !item.outcome && item.local_date >= today;
  return (
    <span className="grid size-6 shrink-0 place-items-center">
      {item.kind === "rest" ? (
        <span className="text-sky">
          <Icon name="moon" className="size-4" />
        </span>
      ) : (
        <span
          aria-hidden="true"
          className="size-4 rounded-full border-[1.5px] border-pine-strong"
        />
      )}
      {todo && <span className="sr-only">Planned</span>}
    </span>
  );
}

/** The choices an unrecorded plan item offers on a day that has come. */
export function outcomeChoices(item: PlanItem): [OutcomeKind, string][] {
  return item.kind === "rest"
    ? [["replaced", "Something else"]]
    : [
        ["partly_done", "Partly"],
        ["skipped", "Skipped"],
        ["replaced", "Something else"],
      ];
}

/** The profile's units, under Today's and You's key; metric until it reads. */
function useUnits(): Units {
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => apiFetch("/api/profile") });
  return profile.data?.units ?? "metric";
}

function useLibrary(): Map<string, Exercise> {
  const library = useQuery({ queryKey: ["exercises"], queryFn: () => apiFetch("/api/exercises") });
  return new Map((library.data?.exercises ?? []).map((x) => [x.id, x]));
}

// "Done Wed, Nov 25 · 1 exercise · Back squat 3 × 5 at 135 lb", "Sore knee",
// "Instead: Run workout", or "Recovery is part of the plan".
function planDetail(
  item: PlanItem,
  sessions: Map<string, Session>,
  library: Map<string, Exercise>,
  units: Units,
): string {
  const outcome = item.outcome;
  const when =
    outcome?.entry_local_date && outcome.entry_local_date !== item.local_date
      ? `${outcome.outcome === "replaced" ? "On" : "Done"} ${shortDate(outcome.entry_local_date)} · `
      : "";
  if (outcome?.outcome === "skipped") return outcome.reason ?? "No reason given";
  if (outcome?.outcome === "replaced" && outcome.entry_id) {
    const session = sessions.get(outcome.entry_id);
    return `${when}Instead: ${session ? `${activityLabel(session.activity_type)} workout` : "another workout"}`;
  }
  if (!item.workout) return `${when}Recovery is part of the plan`;
  const { workout } = item;
  // A recorded ruck reads as what was done: its time, distance and pack weight.
  const done = outcome?.entry_id ? sessions.get(outcome.entry_id) : undefined;
  if (done?.activity_type === "ruck") return `${when}${sessionDetail(done, units)}`;
  const summary = workout.exercises.length
    ? templateSummary(workout, library, units)
    : activityLabel(workout.activity_type);
  return `${when}${summary}`;
}

/**
 * A plan item in a day row: its name in the serif, what it intends or what
 * became of it, and its pill. Planned rest is sky. Tap to record or change it.
 * With `offer`, an unrecorded plan item asks to be marked done (a planned
 * workout) or replaced (planned rest, PLAN-11) by that session, in one tap by
 * the person (plans.ts planOffers).
 */
/** A date's plan items, as Week and the Log list them; `offer` is Week's. */
export function PlanList({
  date,
  items,
  today,
  sessions,
  offers,
  onOpen,
  className = "",
}: {
  date: string;
  items: PlanItem[];
  today: string;
  sessions: Map<string, Session>;
  offers?: Map<string, string>;
  onOpen: (open: { plan: PlanItem }) => void;
  className?: string;
}) {
  return (
    <ul aria-label={`Planned, ${longDate(date)}`} className={`space-y-0.5 ${className}`}>
      {items.map((item) => (
        <PlanRow
          key={item.id}
          item={item}
          today={today}
          sessions={sessions}
          offer={offers?.get(item.id) ?? null}
          onOpen={(plan) => onOpen({ plan })}
        />
      ))}
    </ul>
  );
}

export function PlanRow({
  item,
  today,
  sessions,
  offer,
  onOpen,
}: {
  item: PlanItem;
  today: string;
  sessions: Map<string, Session>;
  offer?: string | null;
  onOpen: (item: PlanItem) => void;
}) {
  const library = useLibrary();
  const units = useUnits();
  const rest = item.kind === "rest";
  const title = planTitle(item);
  // "Strength block · week 4", on its own line so the summary keeps its two.
  const mark = programMark(item.workout);
  return (
    <li className={rest ? "rounded-2xl bg-sky-soft" : ""}>
      <button
        type="button"
        onClick={() => onOpen(item)}
        aria-label={`${title}, ${longDate(item.local_date)}${!item.outcome && item.local_date >= today ? ", planned" : ""}`}
        className={`flex min-h-11 w-full items-center gap-3 rounded-2xl px-2 py-1.5 text-left transition-colors ${
          rest ? "[@media(hover:hover)]:hover:bg-card/60" : "[@media(hover:hover)]:hover:bg-cream"
        }`}
      >
        <PlanMark item={item} today={today} />
        <span className="min-w-0 flex-1">
          <span
            className={`block font-display text-base leading-tight font-semibold ${rest ? "text-sky" : ""}`}
          >
            {title}
          </span>
          {mark && <span className="block text-xs font-semibold text-pine-strong">{mark}</span>}
          {/* Muted, not sky: thin sky on sky-soft read faint in dark (queue, 4 Dec).
              In Week's narrow day columns the whole detail shows, sets and load included. */}
          <span className="line-clamp-2 text-xs text-muted [@container(min-width:56rem)]:line-clamp-none">
            {planDetail(item, sessions, library, units)}
          </span>
        </span>
        <OutcomePill item={item} today={today} />
      </button>
      {offer && <PlanOffer item={item} entryId={offer} />}
    </li>
  );
}

function PlanOffer({ item, entryId }: { item: PlanItem; entryId: string }) {
  const rest = item.kind === "rest";
  const queryClient = useQueryClient();
  const mark = useMutation({
    mutationFn: () =>
      apiFetch("/api/plan-items/{plan_item_id}/outcome", {
        method: "put",
        params: { plan_item_id: item.id },
        body: { outcome: rest ? "replaced" : "done", entry_id: entryId },
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["entries"] }),
  });
  return (
    <div className="flex flex-wrap items-center gap-2 px-2 pb-2">
      <span className="flex-1 text-xs text-muted">
        {rest ? "Planned rest: mark as replaced?" : "Logged: mark this done?"}
      </span>
      <button
        type="button"
        disabled={mark.isPending}
        onClick={() => mark.mutate()}
        className={`inline-flex min-h-11 items-center rounded-2xl px-3 text-sm font-semibold disabled:opacity-50 ${
          rest
            ? "bg-card text-sky [@media(hover:hover)]:hover:bg-card/70"
            : "bg-pine-soft text-pine-strong [@media(hover:hover)]:hover:bg-pine-soft/70"
        }`}
      >
        {rest ? "Mark replaced" : "Mark done"}
      </button>
      {mark.isError && <FailureNote>{failure(mark.error)}</FailureNote>}
    </div>
  );
}

function failure(error: unknown): string {
  if (error instanceof ApiError && error.code === "plan_item_recorded") {
    return "This already has an outcome. Close and open it again to see it.";
  }
  if (error instanceof ApiError && error.details[0]) return error.details[0].problem;
  return "Koach couldn't save that. Try again.";
}

type Action = OutcomeKind | "move" | "remove" | "clear";

/** The quiet link to the plan editor (T73): changing a plan is rare and deliberate. */
export const changeLink =
  "inline-flex min-h-11 items-center gap-1 rounded-xl px-2 text-sm font-semibold text-sky disabled:opacity-50 [@media(hover:hover)]:hover:underline";

/**
 * A plan item's sheet (PLAN-2 to PLAN-7). On a day that has come: Did it as
 * planned in one tap, which for a workout records the plan's sets in a session
 * that fulfils it (T73) and then offers "Add details" on it; Partly, Skipped and Something else open a
 * short form with that outcome chosen, or with an outcome already linked to a
 * session, change it in one tap and keep the session. Clearing an outcome leaves
 * its session in the log. Unrecorded, it can be moved or removed. `start` is
 * the choice tapped on Today's card: Done records as the sheet opens, and the
 * others open with their form.
 */
export function PlanItemSheet({
  item,
  units,
  onClose,
  start,
  onTell,
}: {
  item: PlanItem;
  units: Units;
  onClose: () => void;
  start?: OutcomeKind;
  /** Today's card: a new chat about this workout, its words ready to finish (T81). */
  onTell?: () => void;
}) {
  const queryClient = useQueryClient();
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => apiFetch("/api/profile") });
  const library = useLibrary();
  const today = profile.data ? todayIn(profile.data.time_zone) : item.local_date;
  const rest = item.kind === "rest";
  const title = planTitle(item);
  const mark = programMark(item.workout);
  const future = item.local_date > today;
  // What this sheet recorded, before the week reads it back. A session it made
  // is the linked one from then on, so a later change keeps it.
  const [recorded, setRecorded] = useState<{ kind: OutcomeKind; session?: Session } | null>(null);
  const linkedId = recorded?.session?.id ?? item.outcome?.entry_id ?? null;
  const current = recorded?.kind ?? item.outcome?.outcome ?? null;
  const [form, setForm] = useState<"partly_done" | "skipped" | "replaced" | null>(
    start && start !== "done" ? start : null,
  );
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState(false);
  // Chosen when the sheet opens, so saving again after a lost answer records once.
  const [entryId] = useState(() => crypto.randomUUID());
  const [date, setDate] = useState(future ? today : item.local_date);
  const [activity, setActivity] = useState<ActivityType>(
    item.workout?.activity_type === "run" ? "ride" : "run",
  );
  const [reason, setReason] = useState(item.outcome?.reason ?? "");
  const [moveTo, setMoveTo] = useState(item.local_date);

  const linked = useQuery({
    queryKey: ["training-sessions", linkedId],
    enabled: linkedId !== null && !recorded?.session,
    queryFn: () =>
      apiFetch("/api/training-sessions/{entry_id}", {
        params: { entry_id: linkedId as string },
      }),
  });
  const newSession = (activity_type: ActivityType, outcome: "done" | "partly_done" | "replaced") =>
    apiFetch("/api/training-sessions", {
      method: "post",
      body: {
        id: entryId,
        local_date: outcome === "done" ? item.local_date : date,
        activity_type,
        fulfils: item.id,
        fulfils_outcome: outcome,
      },
    });
  const setOutcome = (body: OutcomeIn) =>
    apiFetch("/api/plan-items/{plan_item_id}/outcome", {
      method: "put",
      params: { plan_item_id: item.id },
      body,
    });

  const save = useMutation({
    mutationFn: async (action: Action): Promise<Session | null> => {
      const params = { plan_item_id: item.id };
      const kind = item.workout?.activity_type;
      if (action === "move") {
        await apiFetch("/api/planned-workouts/{plan_item_id}", {
          method: "patch",
          params,
          body: { local_date: moveTo },
        });
      } else if (action === "remove") {
        await apiFetch("/api/plan-items/{plan_item_id}", { method: "delete", params });
      } else if (action === "clear") {
        await apiFetch("/api/plan-items/{plan_item_id}/outcome", { method: "delete", params });
      } else if (action === "skipped") {
        await setOutcome({ outcome: "skipped", reason: reason.trim() || null });
      } else if (rest && action === "done") {
        await setOutcome({ outcome: "done" });
      } else if (linkedId) {
        // Changing an outcome keeps the session it linked.
        await setOutcome({ outcome: action, entry_id: linkedId });
      } else if (action === "replaced") {
        return newSession(activity, "replaced");
      } else if (kind && action === "done") {
        // Done as planned: the plan's sets, each answering its target (T73).
        const found = await apiFetch("/api/planned-workouts/{plan_item_id}/record", {
          method: "post",
          params,
          body: { id: entryId },
        });
        return found.session;
      } else if (kind) {
        return newSession(kind, action);
      }
      return null;
    },
    onSuccess: async (made, action) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["entries"] }),
        queryClient.invalidateQueries({ queryKey: ["training-sessions"] }),
      ]);
      if (action === "move" || action === "remove" || action === "clear" || action === "skipped") {
        return onClose();
      }
      setForm(null);
      setRecorded((before) => ({ kind: action, session: made ?? before?.session }));
    },
  });

  // Done from Today's card, once: the entry ID makes a second run a repeat.
  const started = useRef(false);
  useEffect(() => {
    if (start !== "done" || started.current) return;
    started.current = true;
    save.mutate("done");
  }, [start, save.mutate]);

  const session = recorded?.session ?? linked.data;
  if (adding && session) {
    return (
      <TrainingSheet
        date={session.local_date}
        units={units}
        session={session}
        title={rest ? undefined : title}
        onClose={onClose}
      />
    );
  }

  if (editing && item.workout) {
    return <PlannedWorkoutSheet item={item} workout={item.workout} onClose={onClose} />;
  }

  const busy = save.isPending;
  const moving = !current && !rest && moveTo !== item.local_date;
  // One tap when nothing more is needed: Done, or a change that keeps a session.
  const choose = (kind: OutcomeKind) => {
    if (kind === "done" || (linkedId && kind !== "skipped")) return save.mutate(kind);
    setForm(kind);
  };
  const choices = outcomeChoices(item);

  return (
    <Sheet
      title={title}
      busy={busy}
      onClose={onClose}
      onSubmit={() => (form ? save.mutate(form) : moving ? save.mutate("move") : onClose())}
      submitLabel={form ? "Save" : "Move"}
      closeOnly={!form && !moving}
      danger={
        current ? (
          <button
            type="button"
            disabled={busy}
            onClick={() => save.mutate("clear")}
            className={dangerButton}
          >
            Clear outcome
          </button>
        ) : (
          <button
            type="button"
            disabled={busy}
            onClick={() => save.mutate("remove")}
            className={dangerButton}
          >
            Remove from plan
          </button>
        )
      }
    >
      <div className={`rounded-2xl p-3 ${rest ? "bg-sky-soft text-sky" : "bg-cream"}`}>
        <p className="text-sm font-semibold">Planned {longDate(item.local_date)}</p>
        {mark && <p className="text-sm font-semibold text-pine-strong">{mark}</p>}
        <p className={`text-sm ${rest ? "" : "text-muted"}`}>
          {planDetail({ ...item, outcome: null }, new Map(), library, units)}
        </p>
      </div>

      {current && (
        <div className="flex flex-wrap items-center gap-2">
          <span className={`${PILL} ${OUTCOME_TONES[current]}`}>{OUTCOME_LABELS[current]}</span>
          {!recorded && item.outcome?.source === "agent" && (
            <span className="text-xs text-muted">
              Recorded by {agentName(item.outcome.agent_id)}
            </span>
          )}
          {session && (
            <button type="button" onClick={() => setAdding(true)} className={secondaryButton}>
              Add details
            </button>
          )}
        </div>
      )}

      {future ? (
        <p className="text-sm text-muted">Outcomes are for days that have come.</p>
      ) : form === null ? (
        <fieldset className="space-y-2">
          <legend className="mb-2 text-sm font-medium">
            {current ? "Change it" : `How did ${rest ? "the rest day" : title} go?`}
          </legend>
          <button
            type="button"
            disabled={busy || current === "done"}
            aria-pressed={current === "done"}
            onClick={() => choose("done")}
            className={`${primaryButton} min-h-12 w-full text-base`}
          >
            {rest ? "Done" : "Done as planned"}
          </button>
          <div className="flex gap-2">
            {choices.map(([kind, label]) => (
              <button
                key={kind}
                type="button"
                disabled={busy || (current === kind && kind !== "skipped")}
                aria-pressed={current === kind}
                onClick={() => choose(kind)}
                className={`${secondaryButton} min-w-0 flex-1 px-3`}
              >
                {label}
              </button>
            ))}
          </div>
        </fieldset>
      ) : form === "skipped" ? (
        <Field id={`${item.id}-reason`} label="Reason (optional)">
          <input
            id={`${item.id}-reason`}
            className={inputClass}
            value={reason}
            maxLength={500}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Busy day, sore, travelling…"
          />
        </Field>
      ) : (
        <div className="space-y-3">
          <p className="text-sm text-muted">
            {form === "partly_done"
              ? "Records a workout for this plan, partly done. Add its details after."
              : rest
                ? "Training instead of rest: record what you did, and the rest reads replaced."
                : "Record what you did instead. The plan stays as it was."}
          </p>
          {form === "replaced" && (
            <Field id={`${item.id}-activity`} label="What you did">
              <select
                id={`${item.id}-activity`}
                className={inputClass}
                value={activity}
                onChange={(e) => setActivity(e.target.value as ActivityType)}
              >
                {ACTIVITIES.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.label}
                  </option>
                ))}
              </select>
            </Field>
          )}
          <Field id={`${item.id}-date`} label="Date">
            <input
              id={`${item.id}-date`}
              type="date"
              className={inputClass}
              value={date}
              max={today}
              onChange={(e) => setDate(e.target.value)}
            />
          </Field>
        </div>
      )}

      {!current && !rest && form === null && item.workout?.activity_type === "strength" && (
        <div className="text-center">
          <button
            type="button"
            disabled={busy}
            onClick={() => setEditing(true)}
            className={changeLink}
          >
            Change the plan…
          </button>
        </div>
      )}
      {!current && !rest && form === null && onTell && (
        <div className="text-center">
          <button type="button" onClick={onTell} className={`${changeLink} text-plum`}>
            Tell Koach how it went
          </button>
        </div>
      )}
      {!current && !rest && form === null && (
        <Field id={`${item.id}-planned-for`} label="Planned for">
          <input
            id={`${item.id}-planned-for`}
            type="date"
            className={inputClass}
            value={moveTo}
            onChange={(e) => setMoveTo(e.target.value)}
          />
        </Field>
      )}
      {save.isError && <FailureNote>{failure(save.error)}</FailureNote>}
    </Sheet>
  );
}

function agentName(agentId: string | null): string {
  return agentId === "koach" || !agentId ? "Koach" : agentId;
}

/** Plan a workout on a date: from one of your workouts, or an activity (PLAN-1). */
export function PlanSheet({ date, onClose }: { date: string; onClose: () => void }) {
  const queryClient = useQueryClient();
  const templates = useQuery({
    queryKey: ["templates"],
    queryFn: () => apiFetch("/api/templates"),
  });
  const library = useLibrary();
  const units = useUnits();
  // Chosen when the sheet opens, so a retry after a lost answer plans once.
  const [id] = useState(() => crypto.randomUUID());
  const plan = useMutation({
    mutationFn: (body: { template_id: string } | { name: string; activity_type: ActivityType }) =>
      apiFetch("/api/planned-workouts", {
        method: "post",
        body: { id, local_date: date, ...body },
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["entries"] });
      onClose();
    },
  });
  const choice =
    "flex min-h-11 w-full flex-col items-start rounded-2xl bg-cream px-3 py-2 text-left disabled:opacity-50 [@media(hover:hover)]:hover:bg-cream-deep";
  return (
    <Sheet
      title={`Plan for ${longDate(date)}`}
      busy={plan.isPending}
      onClose={onClose}
      onSubmit={onClose}
      submitLabel="Close"
      closeOnly
    >
      <section aria-label="Your workouts" className="space-y-2">
        <h3 className="text-sm font-semibold">Your workouts</h3>
        {templates.isError ? (
          <FailureNote>Koach couldn't load your workouts. Close and open this again.</FailureNote>
        ) : !templates.data ? (
          <p className="text-sm text-muted">Loading your workouts…</p>
        ) : templates.data.templates.length === 0 ? (
          <p className="text-sm text-muted">
            No workouts yet. Make one in Training setup, on Week.
          </p>
        ) : (
          <ul className="space-y-2">
            {templates.data.templates.map((t) => (
              <li key={t.id}>
                <button
                  type="button"
                  disabled={plan.isPending}
                  onClick={() => plan.mutate({ template_id: t.id })}
                  className={choice}
                >
                  <span className="font-display text-base font-semibold">{t.name}</span>
                  <span className="block w-full truncate text-xs text-muted">
                    {activityLabel(t.activity_type)} · {templateSummary(t, library, units)}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
      <section aria-label="An activity" className="space-y-2">
        <h3 className="text-sm font-semibold">Or an activity</h3>
        <div className="flex flex-wrap gap-2">
          {ACTIVITIES.filter((a) => a.id !== "strength").map((a) => (
            <button
              key={a.id}
              type="button"
              disabled={plan.isPending}
              onClick={() => plan.mutate({ name: a.label, activity_type: a.id })}
              className={`${secondaryButton} px-3`}
            >
              {a.label}
            </button>
          ))}
        </div>
      </section>
      {plan.isError && <FailureNote>{failure(plan.error)}</FailureNote>}
    </Sheet>
  );
}
