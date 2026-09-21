import { createFileRoute } from "@tanstack/react-router";

interface LoginSearch {
  error?: string;
}

export const Route = createFileRoute("/login")({
  validateSearch: (search: Record<string, unknown>): LoginSearch => ({
    error: typeof search.error === "string" ? search.error : undefined,
  }),
  component: Login,
});

function Login() {
  const { error } = Route.useSearch();
  const message =
    error === "access_denied"
      ? "This account does not have access to Koach."
      : error
        ? "Sign-in could not be completed. Try again."
        : null;

  return (
    <main className="login-page">
      <section className="login-note" aria-labelledby="login-heading">
        <a className="wordmark" href="/login" aria-label="Koach sign in">
          koach
        </a>
        <div className="login-copy">
          <h1 id="login-heading">Your training, kept private.</h1>
          <p>Sign in to see today’s plan and record what actually happened.</p>
        </div>
        {message ? (
          <p className="form-error" role="alert">
            {message}
          </p>
        ) : null}
        <a className="primary-button login-button" href="/auth/login">
          Continue to Koach
        </a>
      </section>
    </main>
  );
}
