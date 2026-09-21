import { useMutation, useQueryClient } from "@tanstack/react-query";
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
        <a className="wordmark" href="/seasons" aria-label="Koach home">
          koach
        </a>
        <nav className="app-nav" aria-label="Main navigation">
          <a href="/seasons">Seasons</a>
          <a href="/account">Account</a>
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
