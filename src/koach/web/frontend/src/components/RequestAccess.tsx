import { ApiError, apiFetch } from "@/lib/api";
import { type FormEvent, useId, useState } from "react";

/**
 * Request access, as in accanto: anyone may leave an email. The answer never
 * says whether it was already listed, so the form reveals nothing about who
 * uses Koach. A request admits no one; the operator adds the address to the
 * sign-up allowlist.
 */
export function RequestAccess({ autoFocus }: { autoFocus?: boolean }) {
  const id = useId();
  const [state, setState] = useState<"idle" | "sending" | "sent">("idle");
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setState("sending");
    setError("");
    try {
      await apiFetch("/api/access-requests", {
        method: "post",
        body: {
          email: String(form.get("email") ?? ""),
          website: String(form.get("website") ?? ""),
        },
      });
      setState("sent");
    } catch (failure) {
      setState("idle");
      setError(
        failure instanceof ApiError && failure.code === "validation_failed"
          ? "Enter a valid email address."
          : failure instanceof ApiError && failure.code === "too_many_requests"
            ? failure.message
            : "That didn't reach Koach. What you typed is still here. Try again.",
      );
    }
  }

  if (state === "sent") {
    return (
      <output className="block rounded-xl bg-card px-3 py-2 text-sm text-ink">
        <span className="font-semibold">You're on the list.</span> You'll hear back when there's
        room.
      </output>
    );
  }
  return (
    <form className="space-y-2" onSubmit={(event) => void submit(event)}>
      <label htmlFor={`${id}-email`} className="block text-sm font-semibold">
        Your email
      </label>
      <input
        id={`${id}-email`}
        name="email"
        type="email"
        required
        maxLength={320}
        autoComplete="email"
        placeholder="you@example.com"
        // biome-ignore lint/a11y/noAutofocus: only after a refused sign-in, where the form is the next step.
        autoFocus={autoFocus}
        className="min-h-11 w-full rounded-xl border border-edge bg-card px-3 text-base text-ink placeholder:text-faint"
      />
      {/* Hidden from people; a bot that fills it in is answered but not stored. */}
      <input
        name="website"
        tabIndex={-1}
        autoComplete="off"
        aria-hidden="true"
        className="absolute -left-[9999px] size-px opacity-0"
      />
      {error && (
        <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
          {error}
        </p>
      )}
      <button
        type="submit"
        disabled={state === "sending"}
        className="inline-flex min-h-11 w-full items-center justify-center rounded-2xl border border-line-strong bg-card px-4 text-sm font-semibold text-ink transition-[background-color,transform] hover:bg-cream active:scale-[0.98] disabled:opacity-50"
      >
        Request access
      </button>
    </form>
  );
}
