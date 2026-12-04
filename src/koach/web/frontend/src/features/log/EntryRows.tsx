import { DrinkSheet } from "@/features/food/DrinkSheet";
import { MealSheet } from "@/features/food/MealSheet";
import { foodRow } from "@/features/food/food";
import { ReflectionSheet } from "@/features/reflections/ReflectionSheet";
import { reflectionRow } from "@/features/reflections/reflections";
import { TrainingSheet } from "@/features/training/TrainingSheet";
import { type Session, activityLabel, sessionDetail } from "@/features/training/training";
import { PlanItemSheet, PlanSheet } from "@/features/week/PlanRows";
import type { PlanItem } from "@/features/week/plans";
import { spoken } from "@/features/you/reminders";
import { apiFetch } from "@/lib/api";
import { Icon } from "@/ui";
import { MeasurementSheet } from "./MeasurementSheet";
import {
  type Entry,
  type MeasurementKind,
  type Units,
  formatValue,
  kindLabels,
} from "./measurements";

// The one entry row of the log: Today's log, Week and Earlier all list entries
// with it, and open what is tapped in the same sheets: an entry to edit (a
// training session with its sets), a new one of a kind on a date, a plan item
// to record, or planning on a date.
export type Open =
  | { entry: Entry; session?: Session }
  | { kind: "meal" | "drink" | "workout" | "reflection"; date: string }
  | { kind: "measurement"; date: string; kinds?: MeasurementKind[] }
  | { plan: PlanItem }
  | { planning: string }
  | null;

export type Sessions = Map<string, Session>;

/**
 * The log from `from` to `to`: its entries, its training sessions' sets
 * joined by entry ID, and its plan items with their outcomes, one range read
 * each, never one per day or entry. Read it under the "entries" key, so a save
 * or an agent's write refreshes it, and one failure fails the whole range.
 */
export async function readLog(from: string, to: string) {
  const query = { from, to };
  const [found, training, planned] = await Promise.all([
    apiFetch("/api/entries", { query }),
    apiFetch("/api/training-sessions", { query }),
    apiFetch("/api/plan-items", { query }),
  ]);
  const sessions: Sessions = new Map(training.training_sessions.map((t) => [t.id, t]));
  return { entries: found.entries, sessions, plans: planned.plan_items };
}

/**
 * Who recorded an entry, when not the person: Koach or an external agent by
 * its API key's name in plum, a device in sky (LOG-2, design.md Pill). Null
 * for the person's own.
 */
export function sourceName(entry: Entry): string | null {
  if (entry.source === "person") return null;
  return entry.agent_name ?? (entry.source === "device" ? "Device" : "Agent");
}

// "Strength workout", "3 exercises · 9 working sets · 45 min".
function rowText(
  entry: Entry,
  session: Session | undefined,
  units: Units,
): { title: string; detail: string } {
  const food = foodRow(entry, units) ?? reflectionRow(entry);
  if (food) return food;
  if (entry.measurement) {
    return { title: kindLabels[entry.measurement.kind], detail: formatValue(entry, units) };
  }
  if (session) {
    return {
      title: `${activityLabel(session.activity_type)} workout`,
      detail: sessionDetail(session, units),
    };
  }
  return { title: "Workout", detail: "" };
}

/** Entries in the order given: tap one to edit it. */
export function EntryRows({
  entries,
  sessions,
  units,
  onOpen,
  done = false,
}: {
  entries: Entry[];
  sessions: Sessions;
  units: Units;
  onOpen: (open: Open) => void;
  /** Recorded workouts nobody planned wear the plan rows' done mark (Week). */
  done?: boolean;
}) {
  return (
    <ul>
      {entries.map((entry) => {
        const session = sessions.get(entry.id);
        const { title, detail } = rowText(entry, session, units);
        const source = sourceName(entry);
        return (
          <li key={entry.id}>
            <button
              type="button"
              onClick={() => onOpen({ entry, session })}
              className="flex min-h-11 w-full items-center gap-3 rounded-2xl px-2 py-1.5 text-left transition-colors [@media(hover:hover)]:hover:bg-cream"
            >
              {done && (
                <span
                  aria-hidden="true"
                  className="grid size-6 shrink-0 place-items-center rounded-full bg-pine text-on-pine"
                >
                  <Icon name="check" className="size-4" />
                </span>
              )}
              <span className="min-w-0 flex-1">
                <span className="flex flex-wrap items-center gap-1.5">
                  <span className="text-sm font-semibold">{title}</span>
                  {source && (
                    <span
                      className={`rounded-full px-2 py-0.5 text-2xs font-semibold ${
                        entry.source === "device"
                          ? "bg-sky-soft text-sky"
                          : "bg-plum-soft text-plum"
                      }`}
                    >
                      {source}
                    </span>
                  )}
                </span>
                {detail && (
                  <span
                    className={`block text-xs tabular-nums ${detail === "—" ? "text-faint" : "text-muted"}`}
                  >
                    {detail}
                  </span>
                )}
                {/* In Week's narrow day columns (container 56rem and up), the time goes under the detail. */}
                {done && entry.local_time && (
                  <span className="hidden text-xs text-faint tabular-nums [@container(min-width:56rem)]:block">
                    {spoken(entry.local_time.slice(0, 5))}
                  </span>
                )}
              </span>
              <span
                className={`shrink-0 text-xs text-faint tabular-nums ${done ? "[@container(min-width:56rem)]:hidden" : ""}`}
              >
                {entry.local_time ? spoken(entry.local_time.slice(0, 5)) : ""}
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

/** The sheet for what is open: the food, measurement, reflection and training sheets. */
export function EntrySheet({
  open,
  units,
  onClose,
}: {
  open: Open;
  units: Units;
  onClose: () => void;
}) {
  if (!open) return null;
  if ("plan" in open) {
    return <PlanItemSheet key={open.plan.id} item={open.plan} units={units} onClose={onClose} />;
  }
  if ("planning" in open) return <PlanSheet date={open.planning} onClose={onClose} />;
  if ("entry" in open) {
    const { entry, session } = open;
    const date = entry.local_date;
    if (session) {
      return <TrainingSheet date={date} units={units} session={session} onClose={onClose} />;
    }
    if (entry.meal)
      return <MealSheet date={date} entry={{ ...entry, meal: entry.meal }} onClose={onClose} />;
    if (entry.drink) {
      return (
        <DrinkSheet
          date={date}
          units={units}
          entry={{ ...entry, drink: entry.drink }}
          onClose={onClose}
        />
      );
    }
    if (entry.reflection) {
      return (
        <ReflectionSheet
          date={date}
          entry={{ ...entry, reflection: entry.reflection }}
          onClose={onClose}
        />
      );
    }
    if (entry.measurement) {
      return (
        <MeasurementSheet
          key={entry.id}
          date={date}
          units={units}
          entry={entry}
          onClose={onClose}
        />
      );
    }
    return null;
  }
  if (open.kind === "meal") return <MealSheet date={open.date} onClose={onClose} />;
  if (open.kind === "drink") return <DrinkSheet date={open.date} units={units} onClose={onClose} />;
  if (open.kind === "workout")
    return <TrainingSheet date={open.date} units={units} onClose={onClose} />;
  if (open.kind === "reflection") return <ReflectionSheet date={open.date} onClose={onClose} />;
  const kinds = "kinds" in open ? open.kinds : undefined;
  return <MeasurementSheet date={open.date} units={units} kinds={kinds} onClose={onClose} />;
}
