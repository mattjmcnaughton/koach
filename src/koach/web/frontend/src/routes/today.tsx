import { TodayScreen } from "@/features/today/TodayScreen";
import { createFileRoute } from "@tanstack/react-router";

export const Route = createFileRoute("/today")({
  component: TodayScreen,
});
