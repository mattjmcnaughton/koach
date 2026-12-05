import { todayIn } from "@/features/log/measurements";
import { activityLabel } from "@/features/training/training";
import type { Units } from "@/features/training/training";
import { Chevron, WeekStrip } from "@/features/week/WeekScreen";
import { addDays, longDate, weekLabel, weekStart, weekdayShort } from "@/features/week/dates";
import { apiFetch } from "@/lib/api";
import { Icon, screenTitle, sectionTitle } from "@/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import {
  HIT_LABELS,
  type Hit,
  type Review,
  type ReviewHabit,
  STATE_LABELS,
  STATE_TONES,
  hitsLine,
  missText,
  planSummary,
  reviewLead,
  reviewMark,
} from "./review";

type Session = Review["days"][number]["sessions"][number];

const card = "rounded-3xl bg-card p-4 shadow-soft";

// The weekly review (T77): the week's plan against what was done, the sets it
// missed, the goals each session served and those nothing served, habit hits,
// and the sessions whose goals are still to settle. It reads only; settling a
// session's goals uses the same write as Finish's Counts toward (T72).
export function ReviewScreen({ week }: { week?: string }) {
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => apiFetch("/api/profile") });
  const navigate = useNavigate();
  const today = profile.data ? todayIn(profile.data.time_zone) : null;
  const start = week ? weekStart(week) : today ? weekStart(today) : null;
  const thisWeek = today ? weekStart(today) : null;
  // Under "entries", so a save anywhere refreshes it.
  const review = useQuery({
    queryKey: ["entries", "weekly-review", start],
    enabled: start !== null,
    queryFn: () => apiFetch("/api/weekly-review", { query: { week: start ?? "" } }),
  });
  const step = (days: number) =>
    start && navigate({ to: "/week/review", search: { week: addDays(start, days) } });
  const stepClass =
    "inline-flex size-11 items-center justify-center rounded-2xl bg-cream-deep text-ink transition-colors [@media(hover:hover)]:hover:bg-line";

  return (
    <div className="space-y-4 [container-type:inline-size]">
      <header className="pt-2">
        <Link
          to="/week"
          className="-ml-1 inline-flex min-h-11 items-center gap-1 text-sm font-semibold text-pine-strong"
        >
          <Chevron left /> Week
        </Link>
        <div className="flex items-end justify-between gap-2">
          <div>
            <h1 className={screenTitle}>Weekly review</h1>
            {start && (
              <p className="text-sm text-muted">
                {start === thisWeek ? `This week · ${weekLabel(start)}` : weekLabel(start)}
              </p>
            )}
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              aria-label="Previous week"
              onClick={() => step(-7)}
              className={stepClass}
            >
              <Chevron left />
            </button>
            <button
              type="button"
              aria-label="Next week"
              onClick={() => step(7)}
              className={stepClass}
            >
              <Chevron />
            </button>
          </div>
        </div>
      </header>
      {profile.isError || review.isError ? (
        <section role="alert" className="rounded-3xl bg-danger-soft p-4 text-sm text-danger">
          <p>Koach couldn't load this week's review.</p>
          <button
            type="button"
            onClick={() => (profile.isError ? profile.refetch() : review.refetch())}
            className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
          >
            Load again
          </button>
        </section>
      ) : !review.data || !profile.data ? (
        <p className="text-sm text-muted">Loading the review…</p>
      ) : (
        <ReviewBody review={review.data} units={profile.data.units} />
      )}
    </div>
  );
}

function ReviewBody({ review, units }: { review: Review; units: Units }) {
  const planNames = new Map(
    review.days.flatMap((d) => d.plans.map((p) => [p.plan_item_id, p.name] as const)),
  );
  const sessionName = (s: Session) =>
    (s.plan_item_id && planNames.get(s.plan_item_id)) || activityLabel(s.activity_type);
  const sessions = new Map(review.days.flatMap((d) => d.sessions.map((s) => [s.entry_id, s])));
  const titles = new Map(review.goals.map((g) => [g.goal_id, g.title]));
  const misses = review.days.flatMap((d) =>
    d.plans.filter((p) => p.misses.length).map((p) => ({ day: d.day, plan: p })),
  );
  const toSettle = [...review.undecided, ...review.no_goal]
    .map((id) => sessions.get(id))
    .filter((s): s is Session => !!s);

  const marks = new Map(review.days.map((d) => [d.day, reviewMark(d)]));
  return (
    <>
      {/* The lead (A14): the week in one serif sentence, then Week's strip. */}
      <div className="space-y-3">
        <p className="font-display text-stat font-medium">{reviewLead(review)}</p>
        <WeekStrip
          start={review.days[0].day}
          today={review.today}
          markOf={(date) => marks.get(date) ?? null}
        />
      </div>
      {/* When the review is wide, the week's plan and what was done take the
          left column and the rest stack beside it (redesign 24). */}
      <div className="space-y-4 wider:grid wider:grid-cols-2 wider:items-start wider:gap-4 wider:space-y-0 wider:has-[>:last-child:empty]:grid-cols-1">
        <section aria-labelledby="plan-done" className={card}>
          <h2 id="plan-done" className={sectionTitle}>
            Plan and done
          </h2>
          <p className="text-sm text-muted">{planSummary(review)}</p>
          <ul className="-mx-1 mt-2 divide-y divide-line">
            {review.days.map((d) => {
              const isToday = d.day === review.today;
              const unplanned = d.sessions.filter((s) => !s.plan_item_id);
              const empty = d.plans.length === 0 && unplanned.length === 0;
              return (
                <li key={d.day} className="flex gap-3 px-1 py-2">
                  <h3
                    className="flex w-14 shrink-0 items-baseline gap-1.5"
                    aria-label={longDate(d.day)}
                  >
                    <span
                      className={`text-xs font-semibold ${isToday ? "text-pine-strong" : "text-muted"}`}
                    >
                      {weekdayShort(d.day)}
                    </span>
                    <span className={sectionTitle}>{Number(d.day.slice(8))}</span>
                  </h3>
                  <div className="min-w-0 flex-1 space-y-1">
                    {d.off && (
                      <span className="inline-block rounded-full bg-stone-soft px-2.5 py-0.5 text-2xs font-semibold text-muted">
                        Off day
                      </span>
                    )}
                    {d.plans.map((p) => (
                      <div key={p.plan_item_id} className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-semibold">{p.name ?? "Rest day"}</span>
                        <span
                          className={
                            STATE_TONES[p.state]
                              ? `rounded-full px-2 py-0.5 text-2xs font-semibold ${STATE_TONES[p.state]}`
                              : "text-xs text-muted"
                          }
                        >
                          {STATE_LABELS[p.state]}
                        </span>
                      </div>
                    ))}
                    {unplanned.map((s) => (
                      <div key={s.entry_id} className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-semibold">
                          {activityLabel(s.activity_type)}
                        </span>
                        <span className="text-2xs text-muted">not planned</span>
                      </div>
                    ))}
                    {empty && !d.off && (
                      <span className="block min-h-6 text-sm text-faint">Nothing planned</span>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        </section>

        {/* Everything else, one stack beside the plan. */}
        <div className="space-y-4">
          {misses.length > 0 && (
            <section aria-labelledby="misses" className={card}>
              <h2 id="misses" className={sectionTitle}>
                Sets short of the plan
              </h2>
              <ul className="mt-1 space-y-2">
                {misses.map(({ day, plan }) => (
                  <li key={plan.plan_item_id}>
                    <p className="text-xs font-semibold text-muted">
                      {weekdayShort(day)} · {plan.name}
                    </p>
                    {plan.misses.map((m) => (
                      <p key={`${m.exercise_id}-${m.set}`} className="text-sm">
                        <span
                          aria-hidden="true"
                          className="inline-block size-2 rounded-full bg-honey align-middle"
                        />{" "}
                        {missText(m, units)}
                      </p>
                    ))}
                  </li>
                ))}
              </ul>
            </section>
          )}

          {review.goals.length > 0 && (
            <section aria-labelledby="goals" className={card}>
              <h2 id="goals" className={sectionTitle}>
                Sessions per goal
              </h2>
              <ul className="-mx-1 mt-1 divide-y divide-line">
                {review.goals
                  .filter((g) => g.session_ids.length)
                  .map((g) => (
                    <li key={g.goal_id} className="flex min-h-11 items-center gap-2 px-1 py-1.5">
                      <span className="min-w-0 flex-1 text-sm font-semibold">{g.title}</span>
                      <span className="shrink-0 text-sm tabular-nums">
                        {g.session_ids.length} session{g.session_ids.length === 1 ? "" : "s"}
                        {g.focus_session_ids.length > 0 && (
                          <span className="text-muted">
                            {" · "}
                            <span className="inline-flex align-[-3px]">
                              <Icon name="target" />
                            </span>
                            <span className="sr-only">focus</span> {g.focus_session_ids.length}
                          </span>
                        )}
                      </span>
                    </li>
                  ))}
              </ul>
              {review.unserved_goal_ids.length > 0 && (
                <div className="mt-3 rounded-2xl bg-cream p-3">
                  <h3 className="text-sm font-semibold">No sessions toward these yet</h3>
                  <ul className="mt-1 space-y-0.5 text-sm text-muted">
                    {review.unserved_goal_ids.map((id) => (
                      <li key={id}>{titles.get(id)}</li>
                    ))}
                  </ul>
                </div>
              )}
            </section>
          )}

          {review.habits.length > 0 && (
            <section aria-labelledby="habits" className={card}>
              <h2 id="habits" className={sectionTitle}>
                Habits
              </h2>
              <ul className="-mx-1 mt-1 divide-y divide-line">
                {review.habits.map((h) => (
                  <HabitRow key={h.habit_id} habit={h} />
                ))}
              </ul>
              <p className="mt-2 text-xs text-muted">
                Off days are skipped. Today counts once it's reached.
              </p>
            </section>
          )}

          {toSettle.length > 0 && (
            <section aria-labelledby="settle" className={card}>
              <h2 id="settle" className={sectionTitle}>
                Which goal was each one for?
              </h2>
              <ul className="mt-1 space-y-3">
                {toSettle.map((s) => (
                  <SettleRow
                    key={s.entry_id}
                    session={s}
                    name={sessionName(s)}
                    goals={review.goals}
                  />
                ))}
              </ul>
            </section>
          )}
        </div>
      </div>
    </>
  );
}

const DOT: Record<Hit, string> = {
  reached: "bg-pine",
  missed: "border-2 border-ink/50",
  not_recorded: "border-2 border-dashed border-line-strong",
  recorded: "bg-ink/25",
  off: "bg-stone-soft",
  in_progress: "border-2 border-pine/60",
  upcoming: "border border-line",
};

function HabitRow({ habit }: { habit: ReviewHabit }) {
  const shown = habit.periods.flatMap((p) => (p.hit ? [{ ...p, hit: p.hit }] : []));
  return (
    <li className="flex min-h-11 items-center gap-2 px-1 py-1.5">
      <span className="min-w-0 flex-1">
        <span className="block text-sm font-semibold">{habit.title}</span>
        <span className="block text-xs text-muted tabular-nums">{hitsLine(habit)}</span>
      </span>
      <span
        role="img"
        aria-label={shown
          .map((p) => `${weekdayShort(p.period_start)} ${HIT_LABELS[p.hit]}`)
          .join(", ")}
        className="flex shrink-0 gap-1"
      >
        {shown.map((p) => (
          <span key={p.period_start} className={`size-3 rounded-full ${DOT[p.hit]}`} />
        ))}
      </span>
    </li>
  );
}

const chip =
  "inline-flex min-h-11 items-center rounded-xl border px-3 text-sm font-semibold transition-colors duration-150 active:scale-[0.98] disabled:opacity-50";
const chipOff = `${chip} border-transparent bg-cream-deep text-ink [@media(hover:hover)]:hover:bg-line`;
const chipOn = `${chip} border-pine bg-pine-soft text-pine-strong`;

/** One tap settles a session: a goal it served, or No goal. */
function SettleRow({
  session,
  name,
  goals,
}: {
  session: Session;
  name: string;
  goals: Review["goals"];
}) {
  const queryClient = useQueryClient();
  const [chosen, setChosen] = useState<string | null>(null);
  const save = useMutation({
    mutationFn: (choice: string) =>
      apiFetch("/api/entries/{entry_id}/goals", {
        method: "put",
        params: { entry_id: session.entry_id },
        body:
          choice === "none"
            ? { none: true }
            : { none: false, goal_ids: [choice], focus_goal_id: null },
      }),
    onMutate: (choice) => setChosen(choice),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["entries"] });
      setChosen(null);
    },
  });
  const isNone = session.goal_links === "none";
  // An ended goal can't be linked any more (T72), so only live ones are chips.
  const live = goals.filter((g) => g.ended_on == null);
  const picked = chosen === "none" ? "No goal" : goals.find((g) => g.goal_id === chosen)?.title;
  const status =
    chosen === null
      ? isNone
        ? "No goal"
        : "Not decided"
      : `${picked ?? ""}${save.isPending ? " · saving…" : ""}`;
  return (
    <li>
      <p className="text-sm">
        <span className="font-semibold">{name}</span>
        <span className="text-muted">
          {" "}
          · {weekdayShort(session.local_date)} · {status}
        </span>
      </p>
      <div className="mt-1 flex flex-wrap gap-2">
        {live.map((g) => (
          <button
            key={g.goal_id}
            type="button"
            aria-pressed={chosen === g.goal_id}
            disabled={save.isPending}
            onClick={() => save.mutate(g.goal_id)}
            className={chosen === g.goal_id ? chipOn : chipOff}
          >
            {g.title}
          </button>
        ))}
        {!isNone && (
          <button
            type="button"
            aria-pressed={chosen === "none"}
            disabled={save.isPending}
            onClick={() => save.mutate("none")}
            className={chosen === "none" ? chipOn : chipOff}
          >
            No goal
          </button>
        )}
      </div>
      {save.isError && (
        <p role="alert" className="mt-1 text-sm text-danger">
          That didn't reach Koach.{" "}
          <button
            type="button"
            onClick={() => chosen && save.mutate(chosen)}
            className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
          >
            Try again
          </button>
        </p>
      )}
    </li>
  );
}
