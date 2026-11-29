import { ApiKeysCard } from "@/features/you/ApiKeysCard";
import { ConnectionsCard } from "@/features/you/ConnectionsCard";
import { SubScreenHeader } from "@/features/you/SubScreenHeader";
import { createFileRoute } from "@tanstack/react-router";

// Its own screen under You, not nested in it, so You and this screen change apart.
// Connecting an app and the list come first; creating a key stays below (R3 TDD 9).
export const Route = createFileRoute("/you_/agents")({
  component: AgentsScreen,
});

function AgentsScreen() {
  return (
    <div className="space-y-4">
      <SubScreenHeader title="External agents" />
      <ConnectionsCard />
      <ApiKeysCard />
    </div>
  );
}
