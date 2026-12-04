import { RequestAccess } from "@/components/RequestAccess";
import { CONNECT_PATH, rememberReturn, rememberedReturn } from "@/features/connect/connect";
import { ApiError, apiFetch } from "@/lib/api";
import { sectionTitle } from "@/ui";
import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";

// Why a sign-in stopped, from the callback's `?refused=` or the start's error
// code. Each says what happened in one sentence and what to do (design.md,
// States: Failure). An address not on the list is not a failure, so it gets its
// own calm card instead of a red note.
const failures: Record<string, string> = {
  unverified:
    "That email address isn't confirmed yet. Open the confirmation email you were sent, then sign in again.",
  time_zone:
    "Koach couldn't read this browser's time zone, and it needs one to date what you record. Update the browser, then try again.",
  expired: "That sign-in took too long or was opened somewhere else. Start again.",
  failed: "Sign-in didn't finish. Try again.",
  unavailable: "Koach couldn't reach the sign-in service. Try again in a moment.",
  network_error: "That didn't reach Koach. Check your connection and try again.",
};

// `return_to` is only ever a consent page, /connect/{uuid}; the server checks it
// again, and anything else lands on Today (R3 TDD 5.4).
export const Route = createFileRoute("/sign-in")({
  validateSearch: (search: Record<string, unknown>): { refused?: string; return_to?: string } => ({
    ...(typeof search.refused === "string" && { refused: search.refused }),
    ...(typeof search.return_to === "string" &&
      CONNECT_PATH.test(search.return_to) && { return_to: search.return_to }),
  }),
  component: SignIn,
});

function SignIn() {
  const search = Route.useSearch();
  const { refused } = search;
  // A refused sign-in comes back with only `refused`: a consent page it started
  // from in this tab is still where the next try returns.
  const [return_to] = useState(
    () => search.return_to ?? (refused ? rememberedReturn() : undefined),
  );
  const [error, setError] = useState<string | undefined>(
    refused && refused !== "not_allowed" ? refused : undefined,
  );
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState(false);

  async function start(switchAccount: boolean) {
    setBusy(true);
    setError(undefined);
    rememberReturn(return_to);
    try {
      const { url } = await apiFetch("/api/auth/start", {
        method: "post",
        body: {
          time_zone: Intl.DateTimeFormat().resolvedOptions().timeZone,
          language: navigator.language,
          switch: switchAccount,
          return_to,
        },
      });
      window.location.assign(url);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.code : "failed");
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto flex min-h-dvh w-full max-w-md flex-col justify-center gap-4 px-4 pt-safe pb-safe">
      <header className="flex items-center justify-center gap-3 px-1">
        <img src="/icons/favicon.svg" alt="" className="size-10" />
        <h1 className="font-display text-title font-medium md:text-3xl text-pine-strong">Koach</h1>
      </header>

      {refused === "not_allowed" ? (
        <section className="space-y-3 rounded-3xl bg-pine-soft/70 p-4">
          <h2 className={sectionTitle}>Not on the list yet</h2>
          <p className="text-sm text-muted">
            Koach is only open to people who've been invited, and that account isn't one of them.
            Leave your email and you'll hear back when there's room, or sign in with the address you
            were invited with.
          </p>
          <RequestAccess autoFocus />
          <button
            type="button"
            disabled={busy}
            onClick={() => start(true)}
            className="inline-flex min-h-11 w-full items-center justify-center rounded-2xl px-4 text-sm font-semibold text-pine-strong transition-[background-color,transform] hover:bg-pine-soft active:scale-[0.98] disabled:opacity-50"
          >
            Use another account
          </button>
        </section>
      ) : (
        <section className="space-y-3 rounded-3xl bg-card p-4 shadow-soft">
          {return_to ? (
            // Q12 default, awaiting Matt: an app on the iPhone opens this in
            // Safari or its own browser, which signs in once on its own.
            <>
              <h2 className={sectionTitle}>Sign in to connect an app</h2>
              <p className="text-sm text-muted">
                An app asked to connect to your Koach. Sign in, and you'll see who's asking before
                anything connects. This browser signs in on its own, even if you're signed in to the
                Koach app.
              </p>
            </>
          ) : (
            <>
              <h2 className={sectionTitle}>Welcome back</h2>
              <p className="text-sm text-muted">
                Your season, plans and log, in one place. Sign in to pick up where you left off.
              </p>
            </>
          )}
          {error && (
            <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
              {failures[error] ?? failures.failed}
            </p>
          )}
          <button
            type="button"
            disabled={busy}
            onClick={() => start(false)}
            className="inline-flex min-h-11 w-full items-center justify-center rounded-2xl bg-pine px-4 text-sm font-semibold text-on-pine transition-[background-color,transform] hover:brightness-110 active:scale-[0.98] disabled:opacity-50"
          >
            {error ? "Sign in again" : "Sign in"}
          </button>
        </section>
      )}
      {refused !== "not_allowed" &&
        (asking ? (
          <section
            aria-labelledby="request-title"
            className="space-y-3 rounded-3xl bg-pine-soft/70 p-4"
          >
            <div>
              <h2 id="request-title" className={sectionTitle}>
                New to Koach?
              </h2>
              <p className="text-sm text-muted">
                Koach is invite-only for now. Leave your email to ask for a place.
              </p>
            </div>
            <RequestAccess autoFocus />
          </section>
        ) : (
          // Audit 18: a quiet link under the card, not a second card competing with Sign in.
          <p className="text-center text-sm text-muted">
            New to Koach?{" "}
            <button
              type="button"
              onClick={() => setAsking(true)}
              className="tap-44 font-semibold text-pine-strong underline underline-offset-2"
            >
              Request access
            </button>
          </p>
        ))}
    </div>
  );
}
