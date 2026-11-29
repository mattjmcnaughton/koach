import { ConnectScreen } from "@/features/connect/ConnectScreen";
import { createFileRoute } from "@tanstack/react-router";

// Outside the tabs, as sign-in is; signed out, the root sends the person to
// sign in and back here (R3 TDD 5.4, Q12 default, awaiting Matt).
export const Route = createFileRoute("/connect/$requestId")({
  component: Connect,
});

function Connect() {
  const { requestId } = Route.useParams();
  // A new request is a new page: nothing typed for one carries to another.
  return <ConnectScreen key={requestId} requestId={requestId} />;
}
