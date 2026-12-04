import { ProcessorsSection } from "@/features/you/ProcessorsSection";
import { SubScreenHeader } from "@/features/you/SubScreenHeader";
import { createFileRoute } from "@tanstack/react-router";

// You › Where your data goes, its own screen from You's row (audit 18).
export const Route = createFileRoute("/you_/data")({
  component: Screen,
});

function Screen() {
  return (
    <div className="space-y-4">
      <SubScreenHeader title="Where your data goes" />
      <ProcessorsSection />
    </div>
  );
}
