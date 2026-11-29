import { ModelKeyCard } from "@/features/you/ModelKeyCard";
import { SubScreenHeader } from "@/features/you/SubScreenHeader";
import { createFileRoute } from "@tanstack/react-router";

// Its own screen under You, not nested in it, so You and this screen change apart.
export const Route = createFileRoute("/you_/model-key")({
  component: ModelKeyScreen,
});

function ModelKeyScreen() {
  return (
    <div className="space-y-4">
      <SubScreenHeader title="Model key" />
      <ModelKeyCard />
    </div>
  );
}
