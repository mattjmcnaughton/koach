import { ConfirmSheet, type Preview } from "@/components/ConfirmSheet";
import { longDate } from "@/features/week/dates";
import { ApiError, apiFetch } from "@/lib/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

// Off days on screen (T43, PLAN-8 to PLAN-10, UI-2, UI-5). Today and
// Week read the dates shown in one range read, beside their log, under
// "entries" so setting or clearing one refreshes both.

/**
 * The off days dated `from` to `to`: each date, and whether the weekly off
 * days make it off (true) or it was set on its own (false).
 */
export function useOffDays(from: string, to: string) {
  return useQuery({
    queryKey: ["entries", "off-days", from, to],
    queryFn: async () => {
      const found = await apiFetch("/api/off-days", { query: { from, to } });
      return new Map(found.off_days.map((o) => [o.on_date, o.weekly ?? false]));
    },
    staleTime: 30_000,
  });
}

async function readPreview(date: string): Promise<Preview> {
  const found = await apiFetch("/api/off-days/{on_date}/preview", { params: { on_date: date } });
  return { lines: found.lines, count: found.count, basis: found.basis };
}

function setOffDay(date: string, basis: string[]) {
  return apiFetch("/api/off-days/{on_date}", {
    method: "put",
    params: { on_date: date },
    body: { remove_plan_item_ids: basis },
  });
}

const plural = (n: number) => `${n} plan ${n === 1 ? "item" : "items"}`;

/**
 * Making `date` an off day, and clearing it. A date with nothing unrecorded
 * planned becomes one at once; otherwise the confirmation sheet lists its plan
 * items, and Confirm removes them and sets the off day in one step (PLAN-8,
 * PROP-9). Clearing is direct, and brings back nothing that was removed.
 * Render `sheet` where the caller's controls are.
 */
export function useOffDay(date: string) {
  const queryClient = useQueryClient();
  const [listed, setListed] = useState<Preview | null>(null);
  // Progress reads under "season" too (Season's recent record).
  const refresh = () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ["entries"] }),
      queryClient.invalidateQueries({ queryKey: ["season"] }),
    ]);
  const set = useMutation({
    mutationFn: async () => {
      const preview = await readPreview(date);
      if (preview.count > 0) return preview;
      try {
        await setOffDay(date, []);
      } catch (error) {
        // Something was planned since the preview: list it instead.
        if (error instanceof ApiError && error.code === "changed_since_listed") {
          return readPreview(date);
        }
        throw error;
      }
      return null;
    },
    onSuccess: async (preview) => {
      if (preview) setListed(preview);
      else await refresh();
    },
  });
  const clear = useMutation({
    mutationFn: () =>
      apiFetch("/api/off-days/{on_date}", { method: "delete", params: { on_date: date } }),
    onSuccess: refresh,
  });
  const sheet = listed && (
    <ConfirmSheet
      title={`Off day on ${longDate(date)}`}
      note="Nothing is planned on an off day, so these go. Recorded plans stay."
      counted={(n) => (n === 0 ? "Nothing planned to remove" : `${plural(n)} to remove`)}
      preview={listed}
      reload={() => readPreview(date)}
      confirm={async (basis) => {
        await setOffDay(date, basis);
        await refresh();
      }}
      onClose={() => setListed(null)}
    />
  );
  return { set, clear, sheet };
}

// Weekly off days (T42): weekdays, 1 = Monday to 7 = Sunday.
export const weeklyKey = ["entries", "weekly-off-days"] as const;
export const weekdayNames = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];

export function useWeeklyOffDays() {
  return useQuery({ queryKey: weeklyKey, queryFn: () => apiFetch("/api/off-days/weekly") });
}

/** "Every Sunday", "Every Saturday and Sunday", or "None". */
export function weeklySummary(weekdays: number[]): string {
  const names = [...weekdays].sort().map((d) => weekdayNames[d - 1]);
  if (names.length === 0) return "None";
  if (names.length === 1) return `Every ${names[0]}`;
  return `Every ${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
}
