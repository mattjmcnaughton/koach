// External agents' API keys (T21, TDD 8a) and OAuth connections (T58, R3 TDD
// 9): listed and revoked only from this browser session. A key is shown once,
// in the create's response, and held only in ApiKeysCard's state until the
// person taps Done. A connection never shows a token.
import { type ApiResult, apiFetch } from "@/lib/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

type Listed = ApiResult<"/api/api-keys">;
export type ApiKey = Listed["keys"][number];
export type Connection = Listed["connections"][number];

/** A key or a connection, as one row in You › External agents. */
export type Agent = ({ kind: "key" } & ApiKey) | ({ kind: "connection" } & Connection);

const queryKey = ["api-keys"] as const;

/** Connections and keys together, newest first (R3 TDD 9). */
export function agentsOf(data: Listed): Agent[] {
  return [
    ...data.connections.map((row) => ({ kind: "connection" as const, ...row })),
    ...data.keys.map((row) => ({ kind: "key" as const, ...row })),
  ].sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at));
}

export function useAgents() {
  return useQuery({
    queryKey,
    queryFn: () => apiFetch("/api/api-keys"),
    retry: false,
    select: agentsOf,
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

/** Revoke a key or disconnect a connection; doing it again changes nothing. */
export function useRevokeApiKey() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      apiFetch("/api/api-keys/{key_id}", { method: "delete", params: { key_id: id } }),
    onSuccess: () => client.invalidateQueries({ queryKey }),
  });
}

const day = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric" });
const on = (at: string) => day.format(new Date(at));

/**
 * A row's line: "Connected Nov 29 · claude.ai · last used Nov 29", "Key ·
 * created Nov 29 · not used yet", or once ended "Disconnected Nov 29 ·
 * claude.ai" and "Key · revoked Nov 29". Last use is to the day.
 */
export function agentLine(agent: Agent): string {
  const used = agent.last_used_at ? `last used ${on(agent.last_used_at)}` : "not used yet";
  if (agent.kind === "connection") {
    return agent.revoked_at
      ? `Disconnected ${on(agent.revoked_at)} · ${agent.client_host}`
      : `Connected ${on(agent.created_at)} · ${agent.client_host} · ${used}`;
  }
  return agent.revoked_at
    ? `Key · revoked ${on(agent.revoked_at)}`
    : `Key · created ${on(agent.created_at)} · ${used}`;
}

/** How each kind ends: by the person only, behind a confirmation (ADR 0008). */
export const ending = {
  connection: {
    verb: "Disconnect",
    busy: "Disconnecting…",
    button: (name: string) => `Disconnect ${name}`,
    title: (name: string) => `Disconnect ${name}?`,
    line: (name: string) =>
      `${name} stops reaching Koach at once, and has to connect again to come back.`,
  },
  key: {
    verb: "Revoke",
    busy: "Revoking…",
    button: (name: string) => `Revoke ${name}'s key`,
    title: (name: string) => `Revoke ${name}'s key?`,
    line: (name: string) => `Anything using ${name}'s key stops reaching Koach at once.`,
  },
} as const;

export function setupLine(origin: string): string {
  return `claude mcp add --transport http koach ${origin}/mcp --header "Authorization: Bearer $KOACH_KEY"`;
}
