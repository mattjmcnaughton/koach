import { AgentSection } from "@/features/you/AgentSection";
import { AppearanceSection } from "@/features/you/AppearanceSection";
import { DeleteDataSection } from "@/features/you/DeleteDataSection";
import { RecordsSection } from "@/features/you/RecordsSection";
import { signOut, signedIn } from "@/lib/session";
import { screenTitle, sectionTitle } from "@/ui";
import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";

export const Route = createFileRoute("/you")({
  loader: () => signedIn(),
  component: You,
});

// You (UI-8, audit 18): a ruled list of the person's settings and what they keep,
// each row opening its own screen, then the agent, the look, and the account.
// One column, until You is 70rem wide: then the list is a column beside the rest (redesign 25).
function You() {
  const me = Route.useLoaderData();
  const [failed, setFailed] = useState(false);
  const leave = (everywhere: boolean) => () => signOut(everywhere).catch(() => setFailed(true));
  return (
    <div className="space-y-4 [container-type:inline-size]">
      <header className="pt-2">
        <h1 className={screenTitle}>You</h1>
      </header>
      <div className="space-y-4 wider:grid wider:grid-cols-2 wider:items-start wider:gap-6 wider:space-y-0">
        <RecordsSection />
        <div className="space-y-4">
          <AgentSection />
          <AppearanceSection />
          <section
            aria-labelledby="sign-in-title"
            className="space-y-3 rounded-3xl bg-card p-4 shadow-soft"
          >
            <div>
              <h2 id="sign-in-title" className={sectionTitle}>
                Signed in
              </h2>
              <p className="text-sm text-muted">{me?.email}</p>
            </div>
            {failed && (
              <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
                That didn't reach Koach, so you're still signed in. Try again.
              </p>
            )}
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={leave(false)}
                className="inline-flex min-h-11 items-center justify-center rounded-2xl bg-cream-deep px-4 text-sm font-semibold text-ink transition-[background-color,transform] hover:bg-line active:scale-[0.98]"
              >
                Sign out
              </button>
              <button
                type="button"
                onClick={leave(true)}
                className="inline-flex min-h-11 items-center justify-center rounded-2xl px-4 text-sm font-semibold text-danger transition-[background-color,transform] hover:bg-danger-soft active:scale-[0.98]"
              >
                Sign out everywhere
              </button>
            </div>
            <p className="text-xs text-muted">
              Sign out everywhere ends Koach on every phone and browser you've used.
            </p>
          </section>
          <DeleteDataSection />
        </div>
      </div>
    </div>
  );
}
