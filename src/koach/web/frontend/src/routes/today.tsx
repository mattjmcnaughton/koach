import { TodayScreen } from "@/features/today/TodayScreen";
import { createFileRoute } from "@tanstack/react-router";

// Today, or an earlier day by ?date= (Matt, 8 Dec), so a past day is linkable
// and survives a reload. A date after today shows today.
export const Route = createFileRoute("/today")({
  validateSearch: (search: Record<string, unknown>): { date?: string } => ({
    date:
      typeof search.date === "string" && /^\d{4}-\d{2}-\d{2}$/.test(search.date)
        ? search.date
        : undefined,
  }),
  component: Today,
});

function Today() {
  const { date } = Route.useSearch();
  return <TodayScreen date={date} />;
}
