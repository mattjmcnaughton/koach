import { queryOptions } from "@tanstack/react-query";
import { apiFetch } from "./api";

export interface Goal {
  id: string;
  season_id: string;
  description: string;
  strategy: string | null;
}

export interface Season {
  id: string;
  name: string;
  starts_on: string;
  ends_on: string | null;
  is_current: boolean;
}

export interface SeasonDetail extends Season {
  goals: Goal[];
}

export function dateRange(season: Season): string {
  return season.ends_on ? `${season.starts_on} to ${season.ends_on}` : `${season.starts_on} onward`;
}

export const seasonKeys = {
  all: ["seasons"] as const,
  list: ["seasons", "list"] as const,
  current: ["seasons", "current"] as const,
  detail: (seasonId: string) => ["seasons", "detail", seasonId] as const,
};

export const seasonsQueryOptions = queryOptions({
  queryKey: seasonKeys.list,
  queryFn: () => apiFetch<Season[]>("/api/v1/seasons"),
});

export const currentSeasonQueryOptions = queryOptions({
  queryKey: seasonKeys.current,
  queryFn: () => apiFetch<SeasonDetail | null>("/api/v1/seasons/current"),
});

export function seasonQueryOptions(seasonId: string) {
  return queryOptions({
    queryKey: seasonKeys.detail(seasonId),
    queryFn: () => apiFetch<SeasonDetail>(`/api/v1/seasons/${seasonId}`),
  });
}
