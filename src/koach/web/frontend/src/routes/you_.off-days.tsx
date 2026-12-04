import { WeeklyOffDaysCard } from "@/features/off-days/WeeklyOffDaysCard";
import { SubScreenHeader } from "@/features/you/SubScreenHeader";
import { createFileRoute } from "@tanstack/react-router";

// You › Off days (T42): the weekdays that are off days every week.
export const Route = createFileRoute("/you_/off-days")({
  component: OffDaysScreen,
});

function OffDaysScreen() {
  return (
    <div className="space-y-4">
      <SubScreenHeader title="Off days" />
      <WeeklyOffDaysCard />
    </div>
  );
}
