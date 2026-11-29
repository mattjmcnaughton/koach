import { SubScreenHeader } from "@/features/you/SubScreenHeader";
import { SkillsScreen } from "@/features/you/skills/SkillsScreen";
import { createFileRoute } from "@tanstack/react-router";

// Its own screen under You, not nested in it, so You and this screen change apart.
export const Route = createFileRoute("/you_/skills")({
  component: () => (
    <div className="space-y-4">
      <SubScreenHeader title="Skills" />
      <SkillsScreen />
    </div>
  ),
});
