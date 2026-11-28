import { TabBar } from "@/components/TabBar";
import { signedIn } from "@/lib/session";
import { Outlet, createRootRoute, redirect, useRouterState } from "@tanstack/react-router";
import { TanStackRouterDevtools } from "@tanstack/router-devtools";

export const Route = createRootRoute({
  // Every screen but sign-in needs a signed-in User (ACC-1).
  beforeLoad: async ({ location }) => {
    if (location.pathname !== "/sign-in" && !(await signedIn())) {
      throw redirect({ to: "/sign-in", replace: true });
    }
  },
  component: Root,
});

// The navigation is on every screen, so the Home Screen app never needs a browser
// back button (PLAT-8). On a phone the content leaves room for the tab bar below
// it; from md up the sidebar sits in the first grid column and the screen's
// column is centred in the rest (docs/product/design.md, Layout).
function Root() {
  // Sign-in stands alone: no navigation leads anywhere until the person is in.
  if (useRouterState({ select: (state) => state.location.pathname }) === "/sign-in") {
    return <Outlet />;
  }
  return (
    <div className="md:grid md:grid-cols-[auto_minmax(0,1fr)]">
      <TabBar />
      <div className="mx-auto min-h-dvh w-full max-w-lg px-4 pt-safe pb-32 md:max-w-3xl md:pt-[max(var(--safe-top),2.5rem)] md:pr-[max(var(--safe-right),2rem)] md:pb-12 md:pl-8">
        <main className="pt-3">
          <Outlet />
        </main>
      </div>
      {import.meta.env.DEV && <TanStackRouterDevtools position="top-right" />}
    </div>
  );
}
