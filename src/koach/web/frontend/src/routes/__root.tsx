import { TabBar } from "@/components/TabBar";
import { Outlet, createRootRoute } from "@tanstack/react-router";
import { TanStackRouterDevtools } from "@tanstack/router-devtools";

export const Route = createRootRoute({
  component: Root,
});

// The tab bar is on every screen, so the Home Screen app never needs a browser
// back button (PLAT-8). Bottom padding keeps content clear of the tab bar.
function Root() {
  return (
    <>
      <div className="mx-auto min-h-dvh max-w-lg px-4 pt-safe pb-32">
        <main className="pt-3">
          <Outlet />
        </main>
      </div>
      <TabBar />
      {import.meta.env.DEV && <TanStackRouterDevtools position="top-right" />}
    </>
  );
}
