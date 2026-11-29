import { readLog } from "@/features/log/EntryRows";
import { useQuery } from "@tanstack/react-query";

/**
 * Today's entries and training sessions, one range read each. Today's log and
 * the quick-add chips share this one query, under "entries", so a save anywhere
 * refreshes both; the second to mount reuses the first's read.
 */
export function useDayLog(date: string) {
  return useQuery({
    queryKey: ["entries", "day", date],
    queryFn: () => readLog(date, date),
    staleTime: 30_000,
  });
}
