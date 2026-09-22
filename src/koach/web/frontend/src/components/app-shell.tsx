import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import type { ReactNode } from "react";
import { logout } from "../lib/auth";

export function AppShell({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const signOut = useMutation({
    mutationFn: () => logout(queryClient),
    onSuccess: () => window.location.assign("/login"),
  });

  return (
    <div className="app-shell">
      <header className="app-header">
        <Link className="wordmark" to="/today" aria-label="Koach home">
          koach
        </Link>
        <nav className="app-nav" aria-label="Main navigation">
          <Link to="/today">Today</Link>
          <Link to="/week">Week</Link>
          <Link to="/history">History</Link>
          <Link to="/seasons">Seasons</Link>
          <Link to="/templates">Templates</Link>
          <Link to="/account">Account</Link>
        </nav>
        <button
          className="quiet-button"
          type="button"
          disabled={signOut.isPending}
          onClick={() => signOut.mutate()}
        >
          {signOut.isPending ? "Signing out…" : "Sign out"}
        </button>
      </header>
      {children}
    </div>
  );
}
