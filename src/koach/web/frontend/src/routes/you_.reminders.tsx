import { RemindersCard } from "@/features/you/RemindersCard";
import { SubScreenHeader } from "@/features/you/SubScreenHeader";
import { createFileRoute } from "@tanstack/react-router";

// You › Reminders (T79), its own screen like the model key's.
export const Route = createFileRoute("/you_/reminders")({
  component: RemindersScreen,
});

function RemindersScreen() {
  return (
    <div className="space-y-4">
      <SubScreenHeader title="Reminders" />
      <RemindersCard />
    </div>
  );
}
