import { SeasonScreen } from "@/features/season/SeasonScreen";
import { createFileRoute } from "@tanstack/react-router";

// Season leads with the season's own name (mock 4), so its title is set there.
export const Route = createFileRoute("/season")({
  component: SeasonScreen,
});
