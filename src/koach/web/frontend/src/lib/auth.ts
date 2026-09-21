import { type QueryClient, queryOptions } from "@tanstack/react-query";
import { apiFetch } from "./api";

export interface Account {
  id: string;
  time_zone: string;
}

export type Session =
  | { authenticated: true; account: Account }
  | { authenticated: false; account: null };

export const sessionQueryKey = ["auth", "session"] as const;

export const sessionQueryOptions = queryOptions({
  queryKey: sessionQueryKey,
  queryFn: () => apiFetch<Session>("/api/v1/auth/session"),
  staleTime: Number.POSITIVE_INFINITY,
});

export async function logout(queryClient: QueryClient): Promise<void> {
  await apiFetch<void>("/auth/logout", { method: "POST" });
  queryClient.setQueryData<Session>(sessionQueryKey, {
    authenticated: false,
    account: null,
  });
}
