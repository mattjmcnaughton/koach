import { SubScreenHeader } from "@/features/you/SubScreenHeader";
import { InstructionsEditor } from "@/features/you/instructions/InstructionsEditor";
import { createFileRoute } from "@tanstack/react-router";

// Its own screen under You, not nested in it, so You and this screen change apart.
export const Route = createFileRoute("/you_/instructions")({
  component: () => (
    <div className="space-y-4">
      <SubScreenHeader title="Instructions" />
      <InstructionsEditor />
    </div>
  ),
});
