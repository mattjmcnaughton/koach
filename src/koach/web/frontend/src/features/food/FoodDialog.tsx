import { type ReactNode, useEffect, useRef } from "react";
import { createPortal } from "react-dom";

export const inputClass =
  "block min-h-11 w-full rounded-xl border border-edge bg-card px-3 text-base text-ink";
export const primaryButton =
  "inline-flex min-h-11 items-center justify-center rounded-2xl bg-pine px-5 text-sm font-semibold text-white transition-[background-color,transform] active:scale-[0.98] disabled:opacity-50 [@media(hover:hover)]:hover:bg-pine-strong";
export const secondaryButton =
  "inline-flex min-h-11 items-center justify-center rounded-2xl border border-line-strong bg-card px-4 text-sm font-semibold text-ink transition-[background-color,transform] active:scale-[0.98] disabled:opacity-50 [@media(hover:hover)]:hover:bg-cream";
export const dangerButton =
  "inline-flex min-h-11 items-center justify-center rounded-2xl px-3 text-sm font-semibold text-danger transition-[background-color,transform] active:scale-[0.98] disabled:opacity-50 [@media(hover:hover)]:hover:bg-danger-soft";

type Props = {
  title: string;
  busy: boolean;
  onClose: () => void;
  onSubmit: () => void;
  /** Bottom left: a destructive action, or nothing. */
  danger?: ReactNode;
  submitLabel: string;
  /** Nothing to submit, such as a picker: one Close in place of Cancel and submit. */
  closeOnly?: boolean;
  /** In place of Cancel, such as Finish's "Keep going" on a live workout (T74). */
  cancelLabel?: string;
  children: ReactNode;
};

// The Sheet of design.md: a bottom sheet on a phone and a centred dialog from md
// up, scrolling inside itself when a meal's portions run long.
export function FoodDialog({
  title,
  busy,
  onClose,
  onSubmit,
  danger,
  submitLabel,
  closeOnly = false,
  cancelLabel,
  children,
}: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  return createPortal(
    <dialog
      ref={dialog}
      aria-label={title}
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onClose();
      }}
      className="fixed inset-x-0 top-auto bottom-0 m-0 max-h-[92dvh] w-full max-w-none overflow-y-auto rounded-t-3xl bg-card p-0 text-ink shadow-dock backdrop:bg-ink/40 md:inset-0 md:m-auto md:max-h-[85dvh] md:max-w-lg md:rounded-3xl"
    >
      <form
        className="space-y-4 p-5 pb-[max(var(--safe-bottom),1.25rem)] md:pb-5"
        onSubmit={(event) => {
          event.preventDefault();
          onSubmit();
        }}
      >
        <h2 className="font-display text-xl font-semibold">{title}</h2>
        {children}
        <div className="flex items-center justify-between gap-2">
          {danger ?? <span />}
          <div className="flex gap-2">
            <button type="button" disabled={busy} onClick={onClose} className={secondaryButton}>
              {cancelLabel ?? (closeOnly ? "Close" : "Cancel")}
            </button>
            {!closeOnly && (
              <button type="submit" disabled={busy} className={primaryButton}>
                {submitLabel}
              </button>
            )}
          </div>
        </div>
      </form>
    </dialog>,
    document.body,
  );
}

/** The red line above a sheet's actions (design.md, States). */
export function FailureNote({ children }: { children: ReactNode }) {
  return (
    <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
      {children}
    </p>
  );
}

/** A label above an input, with an optional ≈ when the value is an estimate. */
export function Field({
  id,
  label,
  estimate,
  children,
}: {
  id: string;
  label: string;
  estimate?: boolean;
  children: ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-semibold">
        {estimate && <span className="text-plum">≈ </span>}
        {label}
      </label>
      {children}
    </div>
  );
}
