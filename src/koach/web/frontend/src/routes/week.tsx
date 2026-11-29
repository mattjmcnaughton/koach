import { WeekScreen } from "@/features/week/WeekScreen";
import { createFileRoute } from "@tanstack/react-router";

export const Route = createFileRoute("/week")({
  component: WeekScreen,
});
