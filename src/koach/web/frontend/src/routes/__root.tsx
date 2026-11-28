import { TabBar } from "@/components/TabBar";
import { Outlet, createRootRoute } from "@tanstack/react-router";
import { TanStackRouterDevtools } from "@tanstack/router-devtools";

export const Route = createRootRoute({
  component: Root,
});

// The navigation is on every screen, so the Home Screen app never needs a browser
// back button (PLAT-8). On a phone the content leaves room for the tab bar below
// it; from md up the sidebar sits in the first grid column and the screen's
// column is centred in the rest (docs/product/design.md, Layout).
function Root() {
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
