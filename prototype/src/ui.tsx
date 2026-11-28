import { type ButtonHTMLAttributes, type ReactNode, useId, useLayoutEffect, useRef } from "react";
import type { Activity, OutcomeKind, Source } from "./domain";
import { BUILT_IN_AGENT, SOURCE_LABELS } from "./domain";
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

/** Where an entry came from, shown only when it wasn't the person: the built-in agent, or an external agent by name, such as Claude. */
export function SourceBadge({ source, agent }: { source: Source; agent?: string }) {
  if (source === "you") return null;
  const style = source === "agent" ? "bg-plum-soft text-plum" : "bg-sky-soft text-sky";
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-2xs font-semibold ${style}`}>
      {source === "agent" && <Icon name="spark" className="size-3" />}
      {source === "agent" ? (agent && agent !== BUILT_IN_AGENT ? agent : "Built-in agent") : SOURCE_LABELS[source]}
    </span>
  );
}

const PILL = "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-2xs font-semibold whitespace-nowrap";

export function Pill({ children, tone = "stone" }: { children: ReactNode; tone?: "stone" | "pine" | "sky" | "honey" | "plum" | "sage" }) {
  const tones = {
    stone: "bg-stone-soft text-muted",
    pine: "bg-pine-soft text-pine-strong",
    sky: "bg-sky-soft text-sky",
    honey: "bg-honey-soft text-honey",
    plum: "bg-plum-soft text-plum",
    sage: "bg-sage-soft text-sage",
  };
  return <span className={`${PILL} ${tones[tone]}`}>{children}</span>;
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
    <span className={`${PILL} ${OUTCOME_STYLES[kind]}`}>
      {kind === "done" && <Icon name="check" className="size-3.5" />}
      {OUTCOME_LABELS[kind]}
    </span>
  );
}

/** Unrecorded is shown as unknown, never as a miss. */
export function UnrecordedPill({ future }: { future: boolean }) {
  return <span className={`${PILL} border border-dashed border-edge py-px font-medium text-muted`}>{future ? "Planned" : "Not recorded"}</span>;
}

const CARD_TONES = { card: "bg-card shadow-soft", sky: "bg-sky-soft", stone: "bg-stone-soft", pine: "bg-pine-soft/70" };
const CARD_PADS = { none: "", sm: "p-2", md: "p-4" };

/** The one surface. Plain cards carry a hairline; tinted cards are states of their own: sky for planned rest, stone for off and paused, pine for open and empty. */
export function Card({ children, className = "", tone = "card", pad = "md" }: { children: ReactNode; className?: string; tone?: keyof typeof CARD_TONES; pad?: keyof typeof CARD_PADS }) {
  return <section className={`rounded-3xl ${CARD_TONES[tone]} ${CARD_PADS[pad]} ${className}`}>{children}</section>;
}

/** A card's or section's heading, with an optional quiet note beside it and an action at the far end. */
export function SectionTitle({ children, note, action, id }: { children: ReactNode; note?: ReactNode; action?: ReactNode; id?: string }) {
  return (
    <div className="flex min-h-11 items-center gap-2">
      <h2 id={id} className="min-w-0 flex-1 font-display text-lg font-semibold">
        {children}
        {note && <span className="ml-2 font-sans text-xs font-normal tracking-normal text-muted">{note}</span>}
      </h2>
      {action}
    </div>
  );
}

type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
const BUTTON_STYLES: Record<ButtonVariant, string> = {
  primary: "bg-pine text-white hover:bg-pine-strong",
  secondary: "border border-line-strong bg-card text-ink hover:bg-cream",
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
      className={`inline-flex min-h-11 items-center justify-center gap-1.5 whitespace-nowrap rounded-2xl px-4 text-sm font-semibold transition-[background-color,transform] active:scale-[0.98] disabled:opacity-50 ${BUTTON_STYLES[variant]} ${className}`}
      {...rest}
    >
      {children}
    </button>
  );
}

/** A 44-point icon button. The label is what a screen reader hears. */
export function IconButton({ icon, label, className = "", ...rest }: { icon: IconName; label: string } & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button type="button" aria-label={label} className={`grid size-11 shrink-0 place-items-center rounded-full text-muted hover:bg-cream hover:text-ink ${className}`} {...rest}>
      <Icon name={icon} className="size-4.5" />
    </button>
  );
}

/**
 * A quiet answer: the Yes and No of a check-in. Unpressed it is an outline;
 * pressed it fills. "No" is never red: it fills ink.
 */
export function AnswerButton({ pressed, tone = "ink", className = "", children, ...rest }: { pressed: boolean; tone?: "pine" | "ink" } & ButtonHTMLAttributes<HTMLButtonElement>) {
  const on = { pine: "border-pine bg-pine text-white", ink: "border-ink bg-ink text-cream" }[tone];
  return (
    <button
      type="button"
      aria-pressed={pressed}
      className={`tap-44 min-h-9 min-w-11 rounded-xl border px-3 text-xs font-semibold ${pressed ? on : "border-edge bg-card text-ink hover:bg-cream"} ${className}`}
      {...rest}
    >
      {children}
    </button>
  );
}

// ---- A habit's recent record ----

export type RecordMarkKind = "reached" | "recorded" | "none" | "off" | "before";

/** One quiet mark for one period. Shape carries the meaning, so colour is never the only signal; a miss is a hollow ring, never red. */
function RecordMarkView({ mark }: { mark: RecordMarkKind }) {
  return (
    <span className="grid size-3 place-items-center" aria-hidden="true">
      {mark === "reached" && <span className="size-2.5 rounded-full bg-pine" />}
      {mark === "recorded" && <span className="size-2.5 rounded-full border-[1.5px] border-muted" />}
      {mark === "none" && <span className="size-1 rounded-full bg-edge" />}
      {mark === "off" && <span className="h-[1.5px] w-2 rounded-full bg-edge" />}
    </span>
  );
}

/** The last 7 days or 4 weeks, oldest first. `label` is the same record in words. */
export function RecordMarks({ marks, label }: { marks: { start: string; mark: RecordMarkKind }[]; label: string }) {
  return (
    <span role="img" aria-label={label} className="inline-flex items-center gap-[3px]">
      {marks.map((m) => (
        <RecordMarkView key={m.start} mark={m.mark} />
      ))}
    </span>
  );
}

/**
 * A keep goal's weeks, oldest first: one quiet mark per week of its window. The
 * same shapes as a habit's record, so a slipped week is a hollow ring, never red.
 */
export function WeekMarks({ marks, label }: { marks: { start: string; mark: "held" | "slipped" | "none" }[]; label: string }) {
  const shape = { held: "reached", slipped: "recorded", none: "none" } as const;
  return (
    <span role="img" aria-label={label} className="inline-flex items-center gap-[3px]">
      {marks.map((m) => (
        <RecordMarkView key={m.start} mark={shape[m.mark]} />
      ))}
    </span>
  );
}

/** The key to the marks, shown once on Season. With a keep goal on the screen, it names what the marks mean for a goal's weeks too. */
export function RecordLegend({ weeks = false }: { weeks?: boolean }) {
  const items: [RecordMarkKind, string][] = [
    ["reached", weeks ? "Reached, or a week held" : "Reached"],
    ["recorded", weeks ? "Recorded, not reached, or a week slipped" : "Recorded, not reached"],
    ["none", "Not recorded"],
    ["off", "Off"],
  ];
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 px-1 text-xs text-muted" aria-label="Key to the marks">
      {items.map(([mark, label]) => (
        <li key={mark} className="flex items-center gap-1.5">
          <RecordMarkView mark={mark} />
          {label}
        </li>
      ))}
    </ul>
  );
}

export function Sheet({
  title,
  note,
  onClose,
  children,
  footer,
  tall = false,
}: {
  title: string;
  /** A quiet pill beside the title, such as the agent mode on the conversation. */
  note?: ReactNode;
  onClose: () => void;
  children: ReactNode;
  footer?: ReactNode;
  /** Full height, for the conversation. */
  tall?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  // A layout effect, so the sheet is open before its content's own effects run, such as the conversation scrolling to a turn.
  useLayoutEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    const dialog = ref.current;
    if (dialog && !dialog.open) {
      dialog.showModal();
      // Focus the field the sheet was opened to type in, otherwise the sheet itself: never a ring on Close.
      (dialog.querySelector<HTMLElement>("[data-autofocus]") ?? dialog).focus();
    }
    return () => {
      if (opener?.isConnected) opener.focus();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      tabIndex={-1}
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
        <header className="flex items-center justify-between gap-3 py-2 pr-2 pl-5">
          <h2 id={titleId} className="min-w-0 font-display text-xl font-semibold">
            {title}
          </h2>
          {note && <span className="mr-auto">{note}</span>}
          <IconButton icon="close" label="Close" onClick={onClose} />
        </header>
        <div className="sheet-body min-h-0 flex-1 overflow-y-auto px-5 pt-1 pb-5">{children}</div>
        {footer && <footer className="flex flex-wrap gap-2 border-t border-line px-5 pt-3 pb-safe [&>*]:mb-2">{footer}</footer>}
      </div>
    </dialog>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <div>
      <label className="block">
        <span className="mb-1.5 block text-sm font-semibold text-ink">{label}</span>
        {children}
      </label>
      {hint && <p className="mt-1.5 text-xs text-muted">{hint}</p>}
    </div>
  );
}

/** Anything typed into: 16 px text so iOS never zooms, a 44-point height, and an edge that meets 3:1. */
export const inputClass =
  "w-full min-h-11 rounded-xl border border-edge bg-card px-3 text-base text-ink placeholder:text-faint focus:border-pine";

/**
 * Something Koach failed to do, such as a save or a request that didn't get through.
 * It says what happened and offers the same action again; what the person typed stays where it is.
 * Red is for this and for removing things, never for anything the person did or didn't do.
 */
export function FailureNote({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return (
    <div role="alert" className="flex items-center gap-2 rounded-2xl bg-danger-soft py-1 pr-1 pl-3 text-sm text-danger">
      <span className="min-w-0 flex-1 py-1.5">{children}</span>
      {action}
    </div>
  );
}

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
    <div className="rounded-2xl border border-plum/25 bg-card p-3" role="group" aria-label="Clarifying question from the agent">
      <p className="flex items-start gap-2 text-sm font-semibold text-plum">
        <Icon name="spark" className="mt-0.5 size-4 shrink-0" /> {question}
      </p>
      {answer ? (
        <p className="mt-1 text-xs text-muted">You answered: {answer}</p>
      ) : (
        <div className="mt-2 flex flex-wrap gap-2">
          {options.map((o, i) => (
            <Button key={o.label} onClick={() => onAnswer(i)}>
              {o.label}
            </Button>
          ))}
        </div>
      )}
    </div>
  );
}

/** A small progress ring. Dashed and empty when nothing is recorded: unknown, never zero. */
export function Ring({ fill, tone = "pine", size = 44 }: { fill: number | null; tone?: "pine" | "honey" | "muted"; size?: number }) {
  const r = 19;
  const c = 2 * Math.PI * r;
  const stroke = tone === "honey" ? "var(--color-honey)" : "var(--color-pine)";
  return (
    <svg viewBox="0 0 44 44" width={size} height={size} aria-hidden="true" className="-rotate-90">
      <circle cx="22" cy="22" r={r} fill="none" stroke={fill === null ? "var(--color-line-strong)" : "var(--color-cream-deep)"} strokeWidth="3.5" strokeDasharray={fill === null ? "2 4.5" : undefined} strokeLinecap="round" />
      {fill !== null && fill > 0 && (
        <circle cx="22" cy="22" r={r} fill="none" stroke={stroke} strokeOpacity={tone === "honey" ? 0.75 : 1} strokeWidth="3.5" strokeLinecap="round" strokeDasharray={`${Math.max(0.02, Math.min(1, fill)) * c} ${c}`} className="transition-[stroke-dasharray] duration-500" />
      )}
    </svg>
  );
}
