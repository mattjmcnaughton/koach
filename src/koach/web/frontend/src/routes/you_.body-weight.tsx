import { BodyWeightSection } from "@/features/you/BodyWeightSection";
import { SubScreenHeader } from "@/features/you/SubScreenHeader";
import { createFileRoute } from "@tanstack/react-router";

// You › Body weight, its own screen from You's row (audit 18).
export const Route = createFileRoute("/you_/body-weight")({
  component: Screen,
});

function Screen() {
  return (
    <div className="space-y-4">
      <SubScreenHeader title="Body weight" />
      <BodyWeightSection />
    </div>
  );
}
