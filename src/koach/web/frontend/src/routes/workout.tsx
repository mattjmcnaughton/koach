import { LiveWorkoutScreen } from "@/features/workout/LiveWorkoutScreen";
import { createFileRoute } from "@tanstack/react-router";

export const Route = createFileRoute("/workout")({
  component: LiveWorkoutScreen,
});
