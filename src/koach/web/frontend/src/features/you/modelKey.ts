// The signed-in User's model key (ADR 0007): read, saved and removed only from
// this browser session. The key goes to Koach once and never comes back.
import { ApiError, type ApiResult, apiFetch } from "@/lib/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

export type ModelKey = ApiResult<"/api/model-key">;

const queryKey = ["model-key"] as const;

export function useModelKey() {
  return useQuery({ queryKey, queryFn: () => apiFetch("/api/model-key"), retry: false });
}

export function useSaveModelKey() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (key: string) => apiFetch("/api/model-key", { method: "put", body: { key } }),
    onSuccess: (saved) => client.setQueryData(queryKey, saved),
  });
}

export function useRemoveModelKey() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch("/api/model-key", { method: "delete" }),
    onSuccess: (removed) => client.setQueryData(queryKey, removed),
  });
}

// The server's refusals are one sentence the person can act on (design.md,
// States); only a request that never reached Koach needs its own.
export function failureMessage(error: unknown): string {
  if (error instanceof ApiError && error.code === "network_error") {
    return "That didn't reach Koach. What you pasted is still here.";
  }
  if (error instanceof ApiError && error.code !== "internal_error") return error.message;
  return "That didn't work. Try again.";
}

const periods: Record<string, string> = { daily: "a day", weekly: "a week", monthly: "a month" };

/** "Up to $10 a month", or "Up to $1 in all" for a one-off allowance. */
export function limitLine(key: ModelKey): string | null {
  if (key.limit_usd === null) return null;
  const amount = Number(key.limit_usd);
  const dollars = Number.isInteger(amount) ? `$${amount}` : `$${amount.toFixed(2)}`;
  return `Up to ${dollars} ${key.limit_reset ? periods[key.limit_reset] : "in all"}`;
}
