import { LinkRow, summaryOf } from "./LinkRow";
import { useApiKeys } from "./apiKeys";

/** You's row for external agents; the screen itself is /you/agents. */
export function ApiKeysRow() {
  const keys = useApiKeys();
  const summary = summaryOf(keys, () => {
    const live = keys.data?.filter((key) => key.revoked_at === null).length ?? 0;
    return live === 0 ? "None connected" : `${live} connected`;
  });
  return <LinkRow to="/you/agents" title="External agents" summary={summary} />;
}
