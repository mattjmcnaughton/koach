// External agents' API keys (T21, TDD 8a): created, listed and revoked only
// from this browser session. A key is shown once, in the create's response,
// and held only in ApiKeysCard's state until the person taps Done.
import { type ApiResult, apiFetch } from "@/lib/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

export type ApiKey = ApiResult<"/api/api-keys">["keys"][number];

const queryKey = ["api-keys"] as const;

export function useApiKeys() {
  return useQuery({
    queryKey,
    queryFn: () => apiFetch("/api/api-keys"),
    retry: false,
    select: (data) => data.keys,
  });
}

export function useCreateApiKey() {
  const client = useQueryClient();
  return useMutation({
    // A fresh ID per create, kept across a retry of the same create.
    mutationFn: (body: { id: string; name: string }) =>
      apiFetch("/api/api-keys", { method: "post", body }),
    onSuccess: () => client.invalidateQueries({ queryKey }),
  });
}

export function useRevokeApiKey() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      apiFetch("/api/api-keys/{key_id}", { method: "delete", params: { key_id: id } }),
    onSuccess: () => client.invalidateQueries({ queryKey }),
  });
}

const day = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric" });

/** "Created Nov 29 · last used Nov 29", or "Revoked Nov 29". */
export function keyLine(key: ApiKey): string {
  if (key.revoked_at) return `Revoked ${day.format(new Date(key.revoked_at))}`;
  const created = `Created ${day.format(new Date(key.created_at))}`;
  return key.last_used_at
    ? `${created} · last used ${day.format(new Date(key.last_used_at))}`
    : `${created} · not used yet`;
}

export function setupLine(origin: string): string {
  return `claude mcp add --transport http koach ${origin}/mcp --header "Authorization: Bearer $KOACH_KEY"`;
}
