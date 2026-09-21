import { createFileRoute } from "@tanstack/react-router";
import { SeasonDetailPage } from "../components/season-detail-page";

export const Route = createFileRoute("/seasons/$seasonId")({
  component: SeasonDetailRoute,
});

function SeasonDetailRoute() {
  const { seasonId } = Route.useParams();
  return <SeasonDetailPage seasonId={seasonId} />;
}
