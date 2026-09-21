import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { apiFetch } from "../lib/api";
import {
  type Account,
  type Session,
  logout,
  sessionQueryKey,
  sessionQueryOptions,
} from "../lib/auth";

export function AccountShell() {
  const queryClient = useQueryClient();
  const { data: session } = useQuery(sessionQueryOptions);
  const [timeZone, setTimeZone] = useState(session?.account?.time_zone ?? "UTC");
  const update = useMutation({
    mutationFn: () =>
      apiFetch<Account>("/api/v1/account", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ time_zone: timeZone }),
      }),
    onSuccess: (account) => {
      queryClient.setQueryData<Session>(sessionQueryKey, {
        authenticated: true,
        account,
      });
    },
  });
  const signOut = useMutation({
    mutationFn: () => logout(queryClient),
    onSuccess: () => window.location.assign("/login"),
  });

  function save(event: FormEvent) {
    event.preventDefault();
    update.mutate();
  }

  return (
    <div className="app-shell">
      <header className="app-header">
        <a className="wordmark" href="/account" aria-label="Koach home">
          koach
        </a>
        <button
          className="quiet-button"
          type="button"
          disabled={signOut.isPending}
          onClick={() => signOut.mutate()}
        >
          {signOut.isPending ? "Signing out…" : "Sign out"}
        </button>
      </header>

      <main className="journal-page">
        <section className="today-note" aria-labelledby="account-heading">
          <p className="date-line">Your training journal</p>
          <h1 id="account-heading">Ready when real life happens.</h1>
          <p className="lede">
            Koach uses your local day for today’s plan and every training entry.
          </p>

          <form className="timezone-form" onSubmit={save}>
            <label htmlFor="time-zone">Time zone</label>
            <p id="time-zone-help">Use a time zone such as America/New_York.</p>
            <input
              id="time-zone"
              name="time_zone"
              value={timeZone}
              aria-describedby="time-zone-help"
              autoComplete="off"
              onChange={(event) => setTimeZone(event.target.value)}
            />
            {update.error ? (
              <p className="form-error" role="alert">
                {update.error.message}
              </p>
            ) : null}
            {update.isSuccess ? <p className="form-success">Time zone saved.</p> : null}
            <button className="primary-button" type="submit" disabled={update.isPending}>
              {update.isPending ? "Saving…" : "Save time zone"}
            </button>
          </form>
        </section>
      </main>
    </div>
  );
}
