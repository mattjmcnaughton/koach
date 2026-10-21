import { type ButtonHTMLAttributes, type ReactNode, useEffect, useId, useRef } from "react";
import type { Activity, OutcomeKind, Source } from "./domain";
import { SOURCE_LABELS } from "./domain";
import { OUTCOME_LABELS } from "./domain";

const ICON_PATHS: Record<string, ReactNode> = {
  today: (
    <>
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
    </>
  ),
  week: (
    <>
      <rect x="3" y="4.5" width="18" height="16" rx="3" />
      <path d="M3 9.5h18M8 2.5v4M16 2.5v4" />
    </>
  ),
  history: (
    <>
      <path d="M3 12a9 9 0 1 0 3-6.7L3 8" />
      <path d="M3 3v5h5M12 7.5V12l3 2" />
    </>
  ),
  season: <path d="M12 21c-4.5-2.5-7-6-7-10a7 7 0 0 1 14 0c0 4-2.5 7.5-7 10zM12 21V10" />,
  plus: <path d="M12 5v14M5 12h14" />,
  check: <path d="M5 12.5l4.5 4.5L19 7.5" />,
  close: <path d="M6 6l12 12M18 6L6 18" />,
  left: <path d="M15 5l-7 7 7 7" />,
  right: <path d="M9 5l7 7-7 7" />,
  moon: <path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z" />,
  edit: <path d="M4 20h4L19 9l-4-4L4 16v4zM13.5 6.5l4 4" />,
  strength: <path d="M6.5 6.5v11M17.5 6.5v11M3.5 9v6M20.5 9v6M6.5 12h11" />,
  ride: (
    <>
      <circle cx="6" cy="16" r="3.5" />
      <circle cx="18" cy="16" r="3.5" />
      <path d="M6 16l4-7h5l3 7M9 6h3M12 16l-2-7" />
    </>
  ),
  run: (
    <>
      <circle cx="14" cy="4.5" r="1.8" />
      <path d="M8 21l3-6 3 2v4M6 11l3-3 4 1 2 4 3 1M11 15l1.5-5" />
    </>
  ),
  walk: (
    <>
      <circle cx="12" cy="4.5" r="1.8" />
      <path d="M10 21l2-6-2-3 1-4 3 3 3 1M14 21l-2-6M9 12l-2 1" />
    </>
  ),
  ruck: (
    <>
      <rect x="6" y="7" width="12" height="14" rx="3" />
      <path d="M9 7V5a3 3 0 0 1 6 0v2M9 14h6" />
    </>
  ),
  other: <path d="M12 3l2.4 5.6L20 9.5l-4.3 3.9L17 19l-5-3-5 3 1.3-5.6L4 9.5l5.6-.9z" />,
  drink: <path d="M6 3h12l-1.5 17a1 1 0 0 1-1 .9h-7a1 1 0 0 1-1-.9zM6.5 8h11" />,
  meal: (
    <>
      <path d="M7 3v8M5 3v5a2 2 0 0 0 4 0V3M7 11v10" />
      <path d="M17 21V3c-2 1-3 4-3 7h3" />
    </>
  ),
  moment: (
    <>
      <circle cx="9" cy="8" r="3" />
      <circle cx="17" cy="9" r="2.5" />
      <path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6M15 14.5c3 0 6 2 6 5" />
    </>
  ),
  reflection: <path d="M4 20l4-1L19 8l-3-3L5 16zM14 7l3 3M4 4h7" />,
  measurement: <path d="M4 19h16M7 19V11M12 19V5M17 19v-6" />,
  spark: <path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5L18 18M6 18l2.5-2.5M15.5 8.5L18 6" />,
  you: (
    <>
      <circle cx="12" cy="8" r="4" />
      <path d="M4 21c0-4 3.6-7 8-7s8 3 8 7" />
    </>
  ),
  log: <path d="M5 4h14v16H5zM9 9h6M9 13h6M9 17h3" />,
  send: <path d="M4 12l16-8-5.5 16-3-6.5zM11.5 13.5L20 4" />,
  down: <path d="M5 9l7 7 7-7" />,
  undo: <path d="M9 14L4 9l5-5M4 9h10a6 6 0 0 1 0 12h-3" />,
  rest: <path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z" />,
  camera: (
    <>
      <path d="M4 8h3l1.5-2.5h7L17 8h3v11H4z" />
      <circle cx="12" cy="13" r="3.5" />
    </>
  ),
};

export type IconName = keyof typeof ICON_PATHS;

export function Icon({ name, className = "size-5" }: { name: IconName | Activity; className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden="true"
    >
      {ICON_PATHS[name]}
    </svg>
  );
}

/** Planned rest shows in sky blue, a positive state of its own. */
export function KindBadge({ icon, small = false }: { icon: IconName | Activity; small?: boolean }) {
  const tone = icon === "rest" ? "bg-sky-soft text-sky" : "bg-pine-soft text-pine";
  return (
    <span className={`grid shrink-0 place-items-center ${tone} ${small ? "size-8 rounded-xl" : "size-10 rounded-2xl"}`}>
      <Icon name={icon} className={small ? "size-4" : "size-5"} />
    </span>
  );
}

/** Where an entry came from. Shown only when it wasn't the person. */
/** Where an entry came from; an agent's entries name the agent, such as Koach or Claude. */
export function SourceBadge({ source, agent }: { source: Source; agent?: string }) {
  if (source === "you") return null;
  const style = source === "agent" ? "bg-plum-soft text-plum" : "bg-sky-soft text-sky";
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold ${style}`}>
      {source === "agent" && <Icon name="spark" className="size-3" />}
      {source === "agent" && agent ? agent : SOURCE_LABELS[source]}
    </span>
  );
}

export function Pill({ children, tone = "stone" }: { children: ReactNode; tone?: "stone" | "pine" | "sky" | "honey" | "plum" | "sage" }) {
  const tones = {
    stone: "bg-stone-soft text-muted",
    pine: "bg-pine-soft text-pine-strong",
    sky: "bg-sky-soft text-sky",
    honey: "bg-honey-soft text-honey",
    plum: "bg-plum-soft text-plum",
    sage: "bg-sage-soft text-sage",
  };
  return <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${tones[tone]}`}>{children}</span>;
}

const pct = (n: number) => `${Math.round(n * 100)}%`;

/** A fill toward the target; "about" shows its on-track band, "at most" its limit. */
export function ProgressBar({ meter }: { meter: { fill: number | null; tone: "pine" | "honey" | "muted"; band?: [number, number] } }) {
  const { fill, tone, band } = meter;
  return (
    <div className="relative h-1.5 w-full rounded-full bg-cream-deep" aria-hidden="true">
      {band && band[0] !== band[1] && <div className="absolute inset-y-0 rounded-full bg-pine-soft ring-1 ring-pine/30" style={{ left: pct(band[0]), width: pct(band[1] - band[0]) }} />}
      {fill !== null && (
        <div className={`relative h-full rounded-full transition-[width] duration-500 ${tone === "honey" ? "bg-honey/70" : "bg-pine"}`} style={{ width: pct(fill) }} />
      )}
      {band && band[0] === band[1] && <div className="absolute -inset-y-1 w-0.5 rounded-full bg-ink/40" style={{ left: pct(band[0]) }} />}
    </div>
  );
}

const OUTCOME_STYLES: Record<OutcomeKind, string> = {
  done: "bg-pine-soft text-pine-strong",
  partial: "bg-honey-soft text-honey",
  skipped: "bg-stone-soft text-muted",
  replaced: "bg-plum-soft text-plum",
};

export function OutcomePill({ kind }: { kind: OutcomeKind }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${OUTCOME_STYLES[kind]}`}>
      {kind === "done" && <Icon name="check" className="size-3.5" />}
      {OUTCOME_LABELS[kind]}
    </span>
  );
}

/** Unrecorded is shown as unknown, never as a miss. */
export function UnrecordedPill({ future }: { future: boolean }) {
  return (
    <span className="inline-flex items-center rounded-full border border-dashed border-line-strong px-2.5 py-0.5 text-xs font-medium text-muted">
      {future ? "Planned" : "Not recorded"}
    </span>
  );
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <section className={`rounded-3xl bg-card p-4 shadow-soft ${className}`}>{children}</section>;
}

type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
const BUTTON_STYLES: Record<ButtonVariant, string> = {
  primary: "bg-pine text-white hover:bg-pine-strong",
  secondary: "bg-cream-deep text-ink hover:bg-line",
  ghost: "text-pine-strong hover:bg-pine-soft",
  danger: "text-danger hover:bg-danger-soft",
};

export function Button({
  variant = "secondary",
  className = "",
  children,
  ...rest
}: { variant?: ButtonVariant } & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      type="button"
      className={`inline-flex min-h-11 items-center justify-center gap-1.5 whitespace-nowrap rounded-2xl px-4 text-sm font-semibold transition-colors disabled:opacity-50 ${BUTTON_STYLES[variant]} ${className}`}
      {...rest}
    >
      {children}
    </button>
  );
}

export function Sheet({
  title,
  onClose,
  children,
  footer,
  tall = false,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
  footer?: ReactNode;
  /** Full height, for the conversation. */
  tall?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
    return () => {
      if (opener?.isConnected) opener.focus();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      className={`sheet ${tall ? "sheet-tall" : ""}`}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => {
        if (e.target === ref.current) onClose();
      }}
    >
      <div className="flex max-h-[inherit] flex-col">
        <header className="flex items-center justify-between gap-3 px-5 pt-5 pb-3">
          <h2 id={titleId} className="font-display text-lg font-semibold">
            {title}
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="grid size-9 place-items-center rounded-full bg-cream-deep text-muted hover:text-ink"
            aria-label="Close"
          >
            <Icon name="close" className="size-4" />
          </button>
        </header>
        <div className="sheet-body min-h-0 flex-1 overflow-y-auto px-5 pb-4">{children}</div>
        {footer && <footer className="flex flex-wrap gap-2 border-t border-line px-5 py-4 pb-safe">{footer}</footer>}
      </div>
    </dialog>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <div>
      <label className="block">
        <span className="mb-1.5 block text-sm font-medium text-ink">{label}</span>
        {children}
      </label>
      {hint && <p className="mt-1 text-xs text-muted">{hint}</p>}
    </div>
  );
}

export const inputClass =
  "w-full min-h-11 rounded-xl border border-line-strong bg-card px-3 text-base text-ink placeholder:text-faint focus:border-pine";

/** A clarifying question from the agent, answered with a tap. Shared by the conversation and the meal sheet. */
export function ClarifyingQuestion({
  question,
  options,
  answer,
  onAnswer,
}: {
  question: string;
  options: { label: string }[];
  answer?: string;
  onAnswer: (index: number) => void;
}) {
  return (
    <div className="rounded-2xl border border-plum-soft bg-card p-3" role="group" aria-label="Clarifying question from the agent">
      <p className="flex items-center gap-2 text-sm font-semibold text-plum">
        <Icon name="spark" className="size-4 shrink-0" /> {question}
      </p>
      {answer ? (
        <p className="mt-1 text-xs text-muted">You answered: {answer}</p>
      ) : (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {options.map((o, i) => (
            <Button key={o.label} className="min-h-9" onClick={() => onAnswer(i)}>
              {o.label}
            </Button>
          ))}
        </div>
      )}
    </div>
  );
}

/** A small progress ring. Grey and empty when nothing is recorded: unknown, never zero. */
export function Ring({ fill, tone = "pine", size = 44 }: { fill: number | null; tone?: "pine" | "honey" | "muted"; size?: number }) {
  const r = 18;
  const c = 2 * Math.PI * r;
  const stroke = tone === "honey" ? "var(--color-honey)" : "var(--color-pine)";
  return (
    <svg viewBox="0 0 44 44" width={size} height={size} aria-hidden="true" className="-rotate-90">
      <circle cx="22" cy="22" r={r} fill="none" stroke="var(--color-cream-deep)" strokeWidth="4" strokeDasharray={fill === null ? "3 4" : undefined} />
      {fill !== null && fill > 0 && (
        <circle cx="22" cy="22" r={r} fill="none" stroke={stroke} strokeOpacity={tone === "honey" ? 0.75 : 1} strokeWidth="4" strokeLinecap="round" strokeDasharray={`${Math.max(0.02, Math.min(1, fill)) * c} ${c}`} className="transition-[stroke-dasharray] duration-500" />
      )}
    </svg>
  );
}
