import { LinkRow, summaryOf } from "./LinkRow";
import { useAgents } from "./apiKeys";

/** You's row for external agents; the screen itself is /you/agents. */
export function ApiKeysRow() {
  const agents = useAgents();
  const summary = summaryOf(agents, () => {
    const live = agents.data?.filter((agent) => agent.revoked_at === null).length ?? 0;
    return live === 0 ? "None connected" : `${live} connected`;
  });
  return <LinkRow to="/you/agents" title="External agents" summary={summary} />;
}
