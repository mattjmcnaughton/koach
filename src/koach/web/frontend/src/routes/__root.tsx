import { PushLifecycle } from "@/components/PushLifecycle";
import { TabBar } from "@/components/TabBar";
import { ConversationOpener, TellKoach } from "@/components/TellKoach";
import { CONNECT_PATH } from "@/features/connect/connect";
import { signedIn } from "@/lib/session";
import { Outlet, createRootRoute, redirect, useRouterState } from "@tanstack/react-router";
import { TanStackRouterDevtools } from "@tanstack/router-devtools";

// Pages that need no Sign-in: sign-in itself, and the page for a request to
// connect that Koach refused before trusting it, which reveals nothing.
const open = new Set(["/sign-in", "/connect/error"]);

export const Route = createRootRoute({
  // Every other screen needs a signed-in User (ACC-1). A consent page signed
  // out leads through sign-in and back to the same request (R3 TDD 5.4).
  beforeLoad: async ({ location }) => {
    if (!open.has(location.pathname) && !(await signedIn())) {
      throw redirect({
        to: "/sign-in",
        search: CONNECT_PATH.test(location.pathname) ? { return_to: location.pathname } : {},
        replace: true,
      });
    }
  },
  component: Root,
});

// The navigation is on every screen, so the Home Screen app never needs a browser
// back button (PLAT-8). On a phone the content leaves room for the tab bar below
// it; from md up the sidebar sits in the first grid column and the screen's
// column is centred in the rest (docs/product/design.md, Layout).
function Root() {
  const path = useRouterState({ select: (state) => state.location.pathname });
  // Sign-in and connecting an app stand alone: the person arrives from another
  // app, and no navigation leads anywhere until they are in (R3 TDD 9).
  if (path === "/sign-in" || path.startsWith("/connect/")) {
    return <Outlet />;
  }
  // The live workout is full screen on a phone: its own bar replaces the tabs (A8, B4).
  const workout = path === "/workout";
  return (
    <ConversationOpener>
      <PushLifecycle />
      <div className="koach-shell md:grid md:grid-cols-[auto_minmax(0,1fr)]">
        <TabBar hideOnPhone={workout} />
        <div
          className={`mx-auto flex min-h-dvh w-full max-w-lg flex-col px-4 pt-safe ${workout ? "pb-safe" : "pb-[calc(4.5rem+var(--safe-bottom))]"} md:max-w-3xl md:pt-[max(var(--safe-top),2.5rem)] md:pr-[max(var(--safe-right),2rem)] md:pb-0 md:pl-8`}
        >
          <main className="flex-1 pt-3">
            <Outlet />
          </main>
          <TellKoach dock={!workout} />
        </div>
        {import.meta.env.DEV && <TanStackRouterDevtools position="top-right" />}
      </div>
    </ConversationOpener>
  );
}
