import type { QueryClient } from "@tanstack/react-query";
import { Outlet, createRootRouteWithContext, redirect } from "@tanstack/react-router";
import { loadSession } from "../lib/auth";

export interface RouterContext {
  queryClient: QueryClient;
}

export const Route = createRootRouteWithContext<RouterContext>()({
  beforeLoad: async ({ context, location }) => {
    const session = await loadSession(context.queryClient);
    if (!session.authenticated && location.pathname !== "/login") {
      throw redirect({ to: "/login" });
    }
    if (session.authenticated && location.pathname === "/login") {
      throw redirect({ to: "/account" });
    }
  },
  component: Outlet,
});
