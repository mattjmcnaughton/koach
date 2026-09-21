import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { AccountShell } from "../components/account-shell";
import { sessionQueryOptions } from "../lib/auth";

export const Route = createFileRoute("/account")({
  component: AccountRoute,
});

function AccountRoute() {
  const { data: session } = useQuery(sessionQueryOptions);
  if (!session?.authenticated) {
    return null;
  }
  return <AccountShell account={session.account} />;
}
