import type { QueryClient } from "@tanstack/react-query";
import { Outlet, createRootRouteWithContext, redirect } from "@tanstack/react-router";
import { sessionQueryOptions } from "../lib/auth";

export interface RouterContext {
  queryClient: QueryClient;
}

export const Route = createRootRouteWithContext<RouterContext>()({
  beforeLoad: async ({ context, location }) => {
    const session = await context.queryClient.ensureQueryData(sessionQueryOptions);
    if (!session.authenticated && location.pathname !== "/login") {
      throw redirect({ to: "/login" });
    }
    if (session.authenticated && location.pathname === "/login") {
      throw redirect({ to: "/seasons" });
    }
  },
  component: Outlet,
});
