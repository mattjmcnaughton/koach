import { DrinkSheet } from "@/features/food/DrinkSheet";
import { MealSheet } from "@/features/food/MealSheet";
import { foodRow } from "@/features/food/food";
import { MeasurementSheet } from "@/features/log/MeasurementSheet";
import { type Entry, type Units, formatValue, kindLabels } from "@/features/log/measurements";

// What Week and Earlier open: an entry to edit, or a new one of a kind on a date.
export type Open =
  | { entry: Entry }
  | { kind: "meal" | "drink" | "measurement"; date: string }
  | null;

// Training sessions read by kind alone until their own row lands (T13).
function rowText(entry: Entry, units: Units): { title: string; detail: string } {
  const food = foodRow(entry, units);
  if (food) return food;
  if (entry.measurement) {
    return { title: kindLabels[entry.measurement.kind], detail: formatValue(entry, units) };
  }
  return { title: "Training session", detail: "" };
}

/** A day's entries, oldest first: tap one to edit it. */
export function EntryRows({
  entries,
  units,
  onOpen,
}: {
  entries: Entry[];
  units: Units;
  onOpen: (open: Open) => void;
}) {
  return (
    <ul>
      {entries.map((entry) => {
        const { title, detail } = rowText(entry, units);
        return (
          <li key={entry.id}>
            <button
              type="button"
              onClick={() => onOpen({ entry })}
              className="flex min-h-11 w-full items-center gap-3 rounded-2xl px-2 py-1.5 text-left transition-colors [@media(hover:hover)]:hover:bg-cream"
            >
              <span className="min-w-0 flex-1">
                <span className="flex flex-wrap items-center gap-1.5">
                  <span className="text-sm font-semibold">{title}</span>
                  {entry.source !== "person" && (
                    <span
                      className={`rounded-full px-2 py-0.5 text-2xs font-semibold ${
                        entry.source === "device"
                          ? "bg-sky-soft text-sky"
                          : "bg-plum-soft text-plum"
                      }`}
                    >
                      {entry.agent_id === "koach" ? "Koach" : (entry.agent_id ?? "Device")}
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
              </span>
              <span className="shrink-0 text-xs text-faint tabular-nums">
                {entry.local_time?.slice(0, 5) ?? ""}
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

/** The sheet for what is open: the food and measurement sheets Today uses. */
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
  if ("entry" in open) {
    const { entry } = open;
    const date = entry.local_date;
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
  return <MeasurementSheet date={open.date} units={units} onClose={onClose} />;
}
