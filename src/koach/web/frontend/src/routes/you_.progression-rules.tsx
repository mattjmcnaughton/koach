import { ActivityRulesSection } from "@/features/progression/ActivityRulesSection";
import { SubScreenHeader } from "@/features/you/SubScreenHeader";
import { createFileRoute } from "@tanstack/react-router";

// You › Progression rules, its own screen from You's row (audit 18).
export const Route = createFileRoute("/you_/progression-rules")({
  component: Screen,
});

function Screen() {
  return (
    <div className="space-y-4">
      <SubScreenHeader title="Progression rules" />
      <ActivityRulesSection />
    </div>
  );
}
