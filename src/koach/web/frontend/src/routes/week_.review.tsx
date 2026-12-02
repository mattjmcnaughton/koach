import { ReviewScreen } from "@/features/review/ReviewScreen";
import { createFileRoute } from "@tanstack/react-router";

// The weekly review (T77), under Week so the Week tab stays current.
export const Route = createFileRoute("/week_/review")({
  validateSearch: (search: Record<string, unknown>): { week?: string } => ({
    week:
      typeof search.week === "string" && /^\d{4}-\d{2}-\d{2}$/.test(search.week)
        ? search.week
        : undefined,
  }),
  component: Review,
});

function Review() {
  const { week } = Route.useSearch();
  return <ReviewScreen key={week ?? "this"} week={week} />;
}
