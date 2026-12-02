import { AgentModeChoice } from "@/features/you/AgentSection";
import { ApiKeysCard } from "@/features/you/ApiKeysCard";
import { ConnectionsCard } from "@/features/you/ConnectionsCard";
import { SubScreenHeader } from "@/features/you/SubScreenHeader";
import { createFileRoute } from "@tanstack/react-router";

// Its own screen under You, not nested in it, so You and this screen change apart.
// Their own mode leads (T80, ADR 0020), then connecting an app and the list;
// creating a key stays below (R3 TDD 9).
export const Route = createFileRoute("/you_/agents")({
  component: AgentsScreen,
});

function AgentsScreen() {
  return (
    <div className="space-y-4">
      <SubScreenHeader title="External agents" />
      <section aria-label="External agents' mode" className="rounded-3xl bg-card p-4 shadow-soft">
        <AgentModeChoice which="external" />
      </section>
      <ConnectionsCard />
      <ApiKeysCard />
    </div>
  );
}
