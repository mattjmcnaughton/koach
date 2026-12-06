import { PushLifecycle } from "@/components/PushLifecycle";
import { TabBar } from "@/components/TabBar";
import { ConversationOpener, TellKoach } from "@/components/TellKoach";
import { TopBar } from "@/components/TopBar";
import { screenWidth } from "@/components/screenWidth";
import { CONNECT_PATH } from "@/features/connect/connect";
import { ReportButton } from "@/features/report/ReportButton";
import { signedIn } from "@/lib/session";
import { Toaster } from "@/ui";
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
// it; from md up the sidebar sits in the first grid column, and the rest is the
// top bar over the screen, its row and the screen in one centred column with
// 32 px gutters (mock 7, screenWidth).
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
        <div className="flex min-h-dvh min-w-0 flex-col">
          <TopBar workout={workout} />
          <div
            className={`mx-auto flex w-full max-w-lg flex-1 flex-col px-4 pt-safe ${workout ? "pb-safe" : "pb-[calc(4.5rem+var(--safe-bottom))]"} md:mx-auto ${screenWidth(path)} md:pt-4 md:pr-[max(var(--safe-right),2rem)] md:pb-10 md:pl-8`}
          >
            <main className="flex-1 pt-3">
              <Outlet />
            </main>
          </div>
          <TellKoach />
          <Toaster />
          <ReportButton workout={workout} />
        </div>
        {import.meta.env.DEV && <TanStackRouterDevtools position="top-right" />}
      </div>
    </ConversationOpener>
  );
}
