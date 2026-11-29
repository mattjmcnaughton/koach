import { SeasonScreen } from "@/features/season/SeasonScreen";
import { createFileRoute } from "@tanstack/react-router";

export const Route = createFileRoute("/season")({
  component: Season,
});

function Season() {
  return (
    <div className="space-y-4">
      <header className="pt-2">
        <h1 className="font-display text-3xl font-semibold">Season</h1>
      </header>
      <SeasonScreen />
    </div>
  );
}
