import { apiFetch } from "@/lib/api";
import type { operations } from "@/lib/api.gen";
import { useQuery } from "@tanstack/react-query";

export type SeriesQuery = operations["read_series_api_series_get"]["parameters"]["query"];

/**
 * One series from /api/series (T87). Under "season", so recording a set, a
 * weigh-in, a check-in or an off day refreshes every chart.
 */
export function useSeries(query: SeriesQuery) {
  return useQuery({
    queryKey: ["season", "series", query],
    queryFn: () =>
      apiFetch("/api/series", {
        query: Object.fromEntries(
          Object.entries(query)
            .filter(([, v]) => v != null)
            .map(([k, v]) => [k, String(v)]),
        ),
      }),
  });
}
