import { ApiKeysCard } from "@/features/you/ApiKeysCard";
import { SubScreenHeader } from "@/features/you/SubScreenHeader";
import { createFileRoute } from "@tanstack/react-router";

// Its own screen under You, not nested in it, so You and this screen change apart.
export const Route = createFileRoute("/you_/agents")({
  component: AgentsScreen,
});

function AgentsScreen() {
  return (
    <div className="space-y-4">
      <SubScreenHeader title="External agents" />
      <ApiKeysCard />
    </div>
  );
}
