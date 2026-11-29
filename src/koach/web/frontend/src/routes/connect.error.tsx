import { ConnectFrame, EndedCard } from "@/features/connect/ConnectFrame";
import { refusalLine } from "@/features/connect/connect";
import { createFileRoute } from "@tanstack/react-router";

// Where /oauth/authorize sends a request it refused before trusting the app's
// redirect, so Koach never redirects anywhere it doesn't trust (R3 TDD 5.4).
// Shown signed in or out: it reveals nothing.
export const Route = createFileRoute("/connect/error")({
  validateSearch: (search: Record<string, unknown>): { code?: string } =>
    typeof search.code === "string" ? { code: search.code } : {},
  component: ConnectError,
});

function ConnectError() {
  const { code } = Route.useSearch();
  return (
    <ConnectFrame>
      <EndedCard
        title="Koach couldn't connect that app"
        line={refusalLine(code)}
        back="Back to Koach"
      />
    </ConnectFrame>
  );
}
