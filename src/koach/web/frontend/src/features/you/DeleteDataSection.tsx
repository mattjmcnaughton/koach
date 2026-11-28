import { ApiError, apiFetch } from "@/lib/api";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

// Delete all my data (ACC-7): a destructive action behind a confirmation sheet,
// a bottom sheet on a phone and a centred dialog from md up (design.md, Sheet).
export function DeleteDataSection() {
  const [open, setOpen] = useState(false);
  return (
    <section
      aria-labelledby="delete-title"
      className="space-y-3 rounded-3xl bg-card p-4 shadow-soft"
    >
      <div>
        <h2 id="delete-title" className="font-display text-lg font-semibold">
          Your data
        </h2>
        <p className="text-sm text-muted">
          Delete your account and everything you've recorded in Koach, for good.
        </p>
      </div>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="inline-flex min-h-11 items-center justify-center rounded-2xl px-4 text-sm font-semibold text-danger transition-[background-color,transform] hover:bg-danger-soft active:scale-[0.98]"
      >
        Delete all my data
      </button>
      {open && <ConfirmDelete onCancel={() => setOpen(false)} />}
    </section>
  );
}

function ConfirmDelete({ onCancel }: { onCancel: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);

  async function confirm() {
    setBusy(true);
    setFailure(null);
    try {
      const { logout_url } = await apiFetch("/api/delete-all-my-data", { method: "post" });
      window.location.assign(logout_url ?? "/sign-in");
    } catch (error) {
      // No Sign-in: the delete already went through (its answer was lost) or this
      // browser was signed out, so there is nothing left to do here.
      if (error instanceof ApiError && error.status === 401) {
        window.location.assign("/sign-in");
        return;
      }
      // Without an answer Koach can't know whether the delete happened.
      setFailure(
        error instanceof ApiError && error.status === 0
          ? "That didn't reach Koach. Try again; if it already went through, you'll be signed out."
          : "Koach couldn't delete your data, so nothing was deleted. Try again.",
      );
      setBusy(false);
    }
  }

  // In document.body, so no parent's spacing moves the sheet off its edge.
  return createPortal(
    <dialog
      ref={dialog}
      aria-labelledby="confirm-delete-title"
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onCancel();
      }}
      className="fixed inset-x-0 top-auto bottom-0 m-0 h-fit w-full max-w-none rounded-t-3xl bg-card p-0 text-ink shadow-dock backdrop:bg-ink/40 md:inset-0 md:m-auto md:max-w-md md:rounded-3xl"
    >
      <div className="space-y-4 p-5 pb-[max(var(--safe-bottom),1.25rem)] md:pb-5">
        <h2 id="confirm-delete-title" className="font-display text-xl font-semibold">
          Delete all your data?
        </h2>
        <div className="space-y-2 text-sm text-muted">
          <p>
            This permanently removes your account and everything in it: your profile, everything
            you've recorded, and the conversation. It also signs you out on every phone and browser.
            It can't be undone.
          </p>
          <p>
            Copies in Neon's restore history (our database provider) and in Logfire's model traces
            expire on those services' own schedules, with no earlier guarantee.
          </p>
        </div>
        {failure && (
          <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
            {failure}
          </p>
        )}
        <div className="flex items-center justify-between gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={confirm}
            className="inline-flex min-h-11 items-center justify-center rounded-2xl bg-danger px-4 text-sm font-semibold text-white transition-[background-color,transform] active:scale-[0.98] disabled:opacity-50"
          >
            {busy ? "Deleting…" : failure ? "Delete again" : "Delete everything"}
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={onCancel}
            className="inline-flex min-h-11 items-center justify-center rounded-2xl border border-line-strong bg-card px-4 text-sm font-semibold text-ink transition-[background-color,transform] hover:bg-cream active:scale-[0.98] disabled:opacity-50"
          >
            Cancel
          </button>
        </div>
      </div>
    </dialog>,
    document.body,
  );
}
