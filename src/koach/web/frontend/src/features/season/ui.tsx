import { ApiError } from "@/lib/api";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type ReactNode, useEffect, useId, useRef } from "react";
import { createPortal } from "react-dom";

// The pieces Season's sheets share: a sheet (bottom sheet on a phone, centred
// dialog from md up), labelled fields and the three buttons (design.md).

export const inputClass =
  "block min-h-11 w-full rounded-xl border border-edge bg-card px-3 text-base text-ink";

export const primaryButton =
  "inline-flex min-h-11 items-center justify-center rounded-2xl bg-pine px-5 text-sm font-semibold text-white transition-[background-color,transform] active:scale-[0.98] disabled:opacity-50 [@media(hover:hover)]:hover:bg-pine-strong";
export const secondaryButton =
  "inline-flex min-h-11 items-center justify-center rounded-2xl border border-line-strong bg-card px-4 text-sm font-semibold text-ink transition-[background-color,transform] active:scale-[0.98] disabled:opacity-50 [@media(hover:hover)]:hover:bg-cream";
export const ghostButton =
  "inline-flex min-h-11 items-center gap-1 rounded-2xl px-3 text-sm font-semibold text-pine-strong transition-colors [@media(hover:hover)]:hover:bg-pine-soft";
export const dangerButton =
  "inline-flex min-h-11 items-center justify-center rounded-2xl px-3 text-sm font-semibold text-danger transition-[background-color,transform] active:scale-[0.98] disabled:opacity-50 [@media(hover:hover)]:hover:bg-danger-soft";

const ICONS = {
  plus: "M12 5v14M5 12h14",
  edit: "M4 20h4L19 9l-4-4L4 16v4zM13.5 6.5l4 4",
};

export function Icon({
  name,
  className = "size-4",
}: { name: keyof typeof ICONS; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className={`shrink-0 ${className}`} fill="none">
      <path
        d={ICONS[name]}
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

/** A 44-point icon button, always with a spoken label (design.md). */
export function IconButton({
  icon,
  label,
  onClick,
  className = "",
}: {
  icon: keyof typeof ICONS;
  label: string;
  onClick: () => void;
  className?: string;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      onClick={onClick}
      className={`grid size-11 shrink-0 place-items-center rounded-full text-muted transition-colors [@media(hover:hover)]:hover:bg-cream [@media(hover:hover)]:hover:text-ink ${className}`}
    >
      <Icon name={icon} className="size-[18px]" />
    </button>
  );
}

export function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: (id: string) => ReactNode;
}) {
  const id = useId();
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-semibold">
        {label}
      </label>
      {children(id)}
      {hint && <p className="text-xs text-muted">{hint}</p>}
    </div>
  );
}

export function Choice<T extends string>({
  legend,
  value,
  options,
  onChange,
  columns = 2,
}: {
  legend: string;
  value: T;
  options: [T, string][];
  onChange: (value: T) => void;
  columns?: number;
}) {
  const name = useId();
  return (
    <fieldset>
      <legend className="mb-1.5 text-sm font-semibold">{legend}</legend>
      <div
        className="grid gap-2"
        style={{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }}
      >
        {options.map(([choice, label]) => (
          <label
            key={choice}
            className={`relative flex min-h-11 items-center justify-center rounded-xl border px-2 text-center text-sm font-semibold transition-colors ${
              value === choice
                ? "border-pine bg-pine-soft text-pine-strong"
                : "border-edge bg-card text-ink [@media(hover:hover)]:hover:bg-cream"
            }`}
          >
            <input
              type="radio"
              name={name}
              value={choice}
              checked={value === choice}
              onChange={() => onChange(choice)}
              className="absolute inset-0 size-full cursor-pointer appearance-none rounded-xl"
            />
            {label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/**
 * Several of a few things, chosen by tapping chips inside a sheet (T75): the
 * goals a new system serves, the systems serving a new goal.
 */
export function Chips({
  legend,
  items,
  chosen,
  onChange,
  children,
}: {
  legend: string;
  items: { id: string; title: string }[];
  chosen: string[];
  onChange: (chosen: string[]) => void;
  children?: ReactNode;
}) {
  return (
    <fieldset>
      <legend className="mb-1.5 text-sm font-semibold">{legend}</legend>
      <div className="flex flex-wrap gap-2">
        {items.map((item) => {
          const on = chosen.includes(item.id);
          return (
            <button
              key={item.id}
              type="button"
              aria-pressed={on}
              onClick={() =>
                onChange(on ? chosen.filter((c) => c !== item.id) : [...chosen, item.id])
              }
              className={`inline-flex min-h-11 items-center gap-1 rounded-full border px-3.5 text-sm font-semibold transition-[background-color,border-color,color,transform] duration-300 active:scale-95 ${
                on
                  ? "border-pine bg-pine-soft text-pine-strong"
                  : "border-edge bg-card text-ink [@media(hover:hover)]:hover:bg-cream"
              }`}
            >
              {on && <span aria-hidden="true">✓</span>}
              {item.title}
            </button>
          );
        })}
        {children}
      </div>
    </fieldset>
  );
}

/** What went wrong with a save, in one sentence; what was typed stays (NFR-3). */
export function failureText(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 422) {
      const detail = error.details[0];
      return detail?.field
        ? `Check ${detail.field.replace(/_/g, " ")}: ${detail.problem}.`
        : error.message;
    }
    if (error.status === 409 || error.status === 403) return error.message;
  }
  return "That didn't reach Koach. What you typed is still here.";
}

export function Sheet({
  title,
  busy,
  error,
  submitLabel,
  onSubmit,
  onClose,
  remove,
  closeOnly = false,
  children,
}: {
  title: string;
  busy: boolean;
  error: unknown;
  submitLabel: string;
  onSubmit: () => void;
  onClose: () => void;
  remove?: { label: string; onClick: () => void };
  /** Nothing to submit: one Close instead of Cancel and the submit button. */
  closeOnly?: boolean;
  children: ReactNode;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  return createPortal(
    <dialog
      ref={dialog}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onClose();
      }}
      className="fixed inset-x-0 top-auto bottom-0 m-0 max-h-[92dvh] w-full max-w-none overflow-y-auto rounded-t-3xl bg-card p-0 text-ink shadow-dock backdrop:bg-ink/40 md:inset-0 md:m-auto md:h-fit md:max-w-lg md:rounded-3xl"
    >
      <form
        className="space-y-4 p-5 pb-[max(var(--safe-bottom),1.25rem)] md:pb-5"
        onSubmit={(event) => {
          event.preventDefault();
          onSubmit();
        }}
      >
        <h2 id={titleId} className="font-display text-xl font-semibold">
          {title}
        </h2>
        {children}
        {error != null && (
          <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
            {failureText(error)}
          </p>
        )}
        <div className="flex items-center justify-between gap-2">
          {remove ? (
            <button type="button" disabled={busy} onClick={remove.onClick} className={dangerButton}>
              {remove.label}
            </button>
          ) : (
            <span />
          )}
          <div className="flex gap-2">
            <button type="button" disabled={busy} onClick={onClose} className={secondaryButton}>
              {closeOnly ? "Close" : "Cancel"}
            </button>
            {!closeOnly && (
              <button type="submit" disabled={busy} className={primaryButton}>
                {busy
                  ? "Saving…"
                  : error != null && submitLabel === "Save"
                    ? "Save again"
                    : submitLabel}
              </button>
            )}
          </div>
        </div>
      </form>
    </dialog>,
    document.body,
  );
}

// Each sheet chooses its IDs when it opens, so saving again after a lost
// answer returns what the first save stored (constitution 3.4).

export function useSave<T>(save: () => Promise<T>, onClose: () => void) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: save,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["season"] });
      onClose();
    },
  });
}

export const blankToNull = (value: string) => (value.trim() === "" ? null : value.trim());
export const decimal = (value: string) => value.trim().replace(/,/g, "");
