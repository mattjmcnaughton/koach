import { ApiError } from "@/lib/api";
import { type ReactNode, useEffect, useId, useRef, useState, useSyncExternalStore } from "react";
import { createPortal } from "react-dom";

// Koach's shared pieces (design.md, Components): one of each, on the tokens in
// src/styles/tokens.css, so a change to how Koach looks lands here once.

// Controls are quiet: one filled button per card or sheet, the rest on a tint
// with no outline, row actions as pine text. Drawn 40 tall; tap-44 keeps the
// hit area. A press settles in 150 ms; reduced motion turns it off (index.css).
const press =
  "transition-[background-color,color,transform,filter] duration-150 ease-out active:scale-[0.97] disabled:pointer-events-none disabled:opacity-50";

export const primaryButton = `tap-44 inline-flex min-h-10 items-center justify-center gap-1.5 rounded-2xl bg-pine px-4 text-sm font-semibold text-on-pine ${press} [@media(hover:hover)]:hover:brightness-110`;
export const secondaryButton = `tap-44 inline-flex min-h-10 items-center justify-center gap-1.5 rounded-2xl bg-cream-deep px-4 text-sm font-semibold text-ink ${press} [@media(hover:hover)]:hover:bg-line`;
/** Text on a plum offer block: ghost, in ink rather than pine. */
export const inkTextButton = `tap-44 inline-flex min-h-10 items-center gap-1 rounded-2xl px-2.5 text-sm font-semibold text-ink ${press} [@media(hover:hover)]:hover:bg-card/60`;
export const ghostButton = `tap-44 inline-flex min-h-10 items-center gap-1 rounded-2xl px-2.5 text-sm font-semibold text-pine-strong ${press} [@media(hover:hover)]:hover:bg-pine-soft`;
/** The one filled destructive action, in a sheet that only asks to confirm it. */
export const dangerFilledButton = `tap-44 inline-flex min-h-10 items-center justify-center rounded-2xl bg-danger px-4 text-sm font-semibold text-card ${press} disabled:opacity-50`;
export const dangerButton = `tap-44 inline-flex min-h-10 items-center justify-center rounded-2xl px-2.5 text-sm font-semibold text-danger ${press} [@media(hover:hover)]:hover:bg-danger-soft`;

/** Anything typed into: the one place the 3:1 edge is drawn. */
export const inputClass =
  "block min-h-11 w-full rounded-xl border border-edge bg-card px-3 text-base text-ink transition-colors placeholder:text-faint focus:border-pine";

/** A card is kept for what the person acts on: a plan item, an offer, a goal. */
export const card = "rounded-3xl bg-card p-4 shadow-soft";

/** A section's label: sans, sentence case. The serif is for the person's own names. */
export const sectionTitle = "text-label font-semibold text-ink";

/** A screen's title, in the serif. */
export const screenTitle = "font-display text-title font-medium md:text-3xl";

const ICONS = {
  plus: "M12 5v14M5 12h14",
  edit: "M4 20h4L19 9l-4-4L4 16v4zM13.5 6.5l4 4",
  close: "M6 6l12 12M18 6 6 18",
  check: "M5 12.5 10 17l9-10",
  left: "M15 5l-7 7 7 7",
  right: "M9 5l7 7-7 7",
  more: "M5 12h.01M12 12h.01M19 12h.01",
  play: "M7 4.5v15l12-7.5z",
  minus: "M5 12h14",
  // A goal's focus: two rings, as a target.
  target: "M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0zM15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0z",
  // A planned rest day.
  moon: "M19.5 14.5A8 8 0 0 1 9.5 4.5a8 8 0 1 0 10 10z",
};

/** The one icon set (A16): 24 px paths drawn at 1.6, shown at 16 or 20 px. */
export function Icon({
  name,
  className = "size-4",
}: { name: keyof typeof ICONS; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className={`shrink-0 ${className}`} fill="none">
      <path
        d={ICONS[name]}
        stroke="currentColor"
        strokeWidth={name === "more" ? 3 : 1.6}
        fill={name === "play" ? "currentColor" : "none"}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

/** An icon with no border: a tint appears on hover and press. Always has a spoken label. */
export function IconButton({
  icon,
  label,
  onClick,
  disabled,
  className = "",
}: {
  icon: keyof typeof ICONS;
  label: string;
  onClick: () => void;
  disabled?: boolean;
  className?: string;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      onClick={onClick}
      disabled={disabled}
      className={`grid size-11 shrink-0 place-items-center rounded-full text-muted transition-[background-color,color,transform] duration-150 active:scale-95 active:bg-cream-deep disabled:opacity-50 [@media(hover:hover)]:hover:bg-cream-deep [@media(hover:hover)]:hover:text-ink ${className}`}
    >
      <Icon name={icon} className="size-5" />
    </button>
  );
}

/**
 * A label above an input, with a hint below and an ≈ when the value is an
 * estimate. Pass an id, or a function that receives one.
 */
export function Field({
  id,
  label,
  hint,
  estimate,
  children,
}: {
  id?: string;
  label: string;
  hint?: string;
  estimate?: boolean;
  children: ReactNode | ((id: string) => ReactNode);
}) {
  const own = useId();
  const fieldId = id ?? own;
  return (
    <div className="space-y-1.5">
      <label htmlFor={fieldId} className="block text-sm font-semibold">
        {estimate && <span className="text-plum">≈ </span>}
        {label}
      </label>
      {typeof children === "function" ? children(fieldId) : children}
      {hint && <p className="text-xs text-muted">{hint}</p>}
    </div>
  );
}

/** One of a few choices on a tinted track, two columns unless told; the chosen one lifts onto a card. */
export function Segmented<T extends string>({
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
        className="grid gap-0.5 rounded-[0.5625rem] bg-cream-deep p-0.5"
        style={{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }}
      >
        {options.map(([choice, label]) => (
          <label
            key={choice}
            className={`relative flex min-h-11 items-center justify-center rounded-[0.4375rem] px-2 text-center text-sm font-semibold transition-[background-color,color,box-shadow] duration-150 has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-pine ${
              value === choice
                ? "bg-card text-pine-strong shadow-soft"
                : "text-muted [@media(hover:hover)]:hover:text-ink"
            }`}
          >
            <input
              type="radio"
              name={name}
              value={choice}
              checked={value === choice}
              onChange={() => onChange(choice)}
              className="absolute inset-0 size-full cursor-pointer appearance-none rounded-[0.4375rem] focus-visible:outline-none"
            />
            {label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/** Several of a few things, chosen by tapping chips: the goals a system serves. */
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
              className={`tap-44 inline-flex min-h-9 items-center gap-1 rounded-full px-3.5 text-sm font-semibold transition-[background-color,color,transform] duration-150 active:scale-95 ${
                on
                  ? "bg-pine-soft text-pine-strong"
                  : "bg-cream-deep text-ink [@media(hover:hover)]:hover:bg-line"
              }`}
            >
              {on && <Icon name="check" className="-ml-1 size-4" />}
              {item.title}
            </button>
          );
        })}
        {children}
      </div>
    </fieldset>
  );
}

/** The red line above a sheet's actions (design.md, States). */
export function FailureNote({ children }: { children: ReactNode }) {
  return (
    <p role="alert" className="rounded-2xl bg-danger-soft px-3 py-2 text-sm text-danger">
      {children}
    </p>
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

/** A submit label that says Saving… while busy and Save again after a failed save. */
export function saveLabel(label: string, busy: boolean, error: unknown) {
  if (busy) return "Saving…";
  return error != null && label === "Save" ? "Save again" : label;
}

/**
 * A sheet's frame: a bottom sheet on a phone and a centred dialog from md up.
 * ui-sheet (index.css) gives it its rise and its scrim.
 */
export const sheetClass =
  "ui-sheet fixed inset-x-0 top-auto bottom-0 m-0 max-h-[92dvh] w-full max-w-none overflow-hidden rounded-t-sheet bg-card p-0 text-ink shadow-sheet md:inset-0 md:m-auto md:h-fit md:max-h-[85dvh] md:max-w-lg md:rounded-sheet md:shadow-pop";

/**
 * The one sheet (design.md, Sheet): a grabber, the title in the serif, Close at
 * the top right, the fields scrolling, and a footer that stays in reach with
 * one primary action. Close is the cancel; a sheet with nothing to submit has
 * no footer unless it holds a destructive action.
 */
export function Sheet({
  title,
  busy,
  onClose,
  onSubmit,
  submitLabel,
  closeOnly = false,
  cancelLabel,
  error,
  danger,
  remove,
  children,
}: {
  title: string;
  busy: boolean;
  onClose: () => void;
  onSubmit: () => void;
  submitLabel: string;
  /** Nothing to submit, such as a picker. */
  closeOnly?: boolean;
  /** A second way out in the footer, such as Finish's "Keep going" (T74). */
  cancelLabel?: string;
  /** A failed save, said in one sentence above the footer. */
  error?: unknown;
  /** Bottom left: a destructive action. */
  danger?: ReactNode;
  remove?: { label: string; onClick: () => void };
  children: ReactNode;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const body = useRef<HTMLDivElement>(null);
  const titleId = useId();
  useEffect(() => {
    dialog.current?.showModal();
    body.current?.querySelector<HTMLElement>("input, select, textarea, button")?.focus();
  }, []);
  const left =
    danger ??
    (remove && (
      <button type="button" disabled={busy} onClick={remove.onClick} className={dangerButton}>
        {remove.label}
      </button>
    ));
  const footer = !closeOnly || cancelLabel != null || left;
  return createPortal(
    <dialog
      ref={dialog}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onClose();
      }}
      className={sheetClass}
    >
      <form
        className="flex max-h-[92dvh] flex-col md:max-h-[85dvh]"
        onSubmit={(event) => {
          event.preventDefault();
          onSubmit();
        }}
      >
        <div
          aria-hidden="true"
          className="mx-auto mt-2 h-1 w-9 shrink-0 rounded-full bg-line-strong md:hidden"
        />
        <header className="flex shrink-0 items-center gap-2 pt-2 pr-2 pl-5 md:pt-3">
          <h2 id={titleId} className="min-w-0 flex-1 font-display text-xl font-semibold">
            {title}
          </h2>
          <IconButton icon="close" label="Close" disabled={busy} onClick={onClose} />
        </header>
        <div
          ref={body}
          className={`min-h-0 flex-1 space-y-4 overflow-y-auto overscroll-contain px-5 pt-2 ${
            footer ? "pb-4" : "pb-[max(var(--safe-bottom),1.25rem)] md:pb-5"
          }`}
        >
          {children}
          {error != null && <FailureNote>{failureText(error)}</FailureNote>}
        </div>
        {footer && (
          <footer className="flex shrink-0 items-center justify-between gap-2 border-t border-line px-5 pt-3 pb-[max(var(--safe-bottom),0.75rem)] md:pb-4">
            {left || <span />}
            <div className="flex gap-2">
              {cancelLabel != null && (
                <button type="button" disabled={busy} onClick={onClose} className={secondaryButton}>
                  {cancelLabel}
                </button>
              )}
              {!closeOnly && (
                <button type="submit" disabled={busy} className={primaryButton}>
                  {submitLabel}
                </button>
              )}
            </div>
          </footer>
        )}
      </form>
    </dialog>,
    document.body,
  );
}

/**
 * Optional fields behind one quiet disclosure (audit 15), so a sheet opens on what
 * it needs. `filled`, true while any of them holds a value, keeps it open, so
 * nothing typed is ever hidden.
 */
export function MoreOptions({ filled, children }: { filled?: boolean; children: ReactNode }) {
  const [toggled, setOpen] = useState(false);
  const open = toggled || !!filled;
  const id = useId();
  const shown = useRef<HTMLDivElement>(null);
  // Opened at a sheet's foot, the fields would land below the fold: bring them up.
  const opened = useRef(false);
  useEffect(() => {
    if (open && opened.current) shown.current?.scrollIntoView({ block: "nearest" });
    opened.current = true;
  }, [open]);
  return (
    <div className="space-y-4">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        onClick={() => setOpen(!open)}
        className="-ml-2 inline-flex min-h-11 items-center gap-1 rounded-2xl px-2 text-sm font-semibold text-pine-strong [@media(hover:hover)]:hover:bg-cream"
      >
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth={1.8}
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
          className={`size-4 transition-transform ${open ? "rotate-90" : ""}`}
        >
          <path d="m9 6 6 6-6 6" />
        </svg>
        More options
      </button>
      {open && (
        <div id={id} ref={shown} className="space-y-4">
          {children}
        </div>
      )}
    </div>
  );
}

// One toast for the app (A3): a save says so for 2.6 s. It sits at the top edge,
// under the safe area on a phone and the top bar on the web, so it never covers
// the rows a save just added at the foot of the screen. A message outlives the
// screen that set it, so Finish can say so after it goes back to Today.
let toastMessage: { text: string; at: number } | null = null;
const toastListeners = new Set<() => void>();
export function toast(text: string) {
  toastMessage = { text, at: Date.now() };
  for (const listener of toastListeners) listener();
}
function subscribeToast(listener: () => void) {
  toastListeners.add(listener);
  return () => toastListeners.delete(listener);
}
export function Toaster() {
  const message = useSyncExternalStore(subscribeToast, () => toastMessage);
  useEffect(() => {
    if (!message) return;
    const t = setTimeout(() => {
      if (toastMessage === message) toast("");
    }, 2600);
    return () => clearTimeout(t);
  }, [message]);
  const shown = !!message?.text;
  return (
    <output
      aria-live="polite"
      className={`fixed top-[calc(var(--safe-top)+0.75rem)] left-1/2 z-50 max-w-[calc(100vw-2rem)] -translate-x-1/2 truncate rounded-2xl bg-ink px-4 py-2 text-sm font-semibold text-card shadow-dock transition-[opacity,transform] duration-300 motion-reduce:transition-none md:top-[4.5rem] ${shown ? "translate-y-0 opacity-100" : "pointer-events-none -translate-y-3 opacity-0"}`}
    >
      {message?.text}
    </output>
  );
}
