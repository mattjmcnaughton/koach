import type { RecordMark } from "./progress";

type Mark = NonNullable<RecordMark["mark"]>;

// One quiet mark per period (design.md, Recent record): shape carries the
// meaning, so colour never has to, and a miss is a hollow ring, never red.
function MarkView({ mark }: { mark: Mark | null }) {
  return (
    <span className="grid size-3 place-items-center" aria-hidden="true">
      {mark === "reached" && <span className="size-2.5 rounded-full bg-pine" />}
      {mark === "recorded" && (
        <span className="size-2.5 rounded-full border-[1.5px] border-muted" />
      )}
      {mark === "not_recorded" && <span className="size-1 rounded-full bg-edge" />}
      {mark === "off" && <span className="h-[1.5px] w-2 rounded-full bg-edge" />}
    </span>
  );
}

/** The last 7 days or 4 weeks, oldest first; `label` is the same record in words. */
export function RecordMarks({ record, label }: { record: RecordMark[]; label: string }) {
  return (
    <span role="img" aria-label={label} className="inline-flex items-center gap-[3px]">
      {record.map((m) => (
        <MarkView key={m.period_start} mark={m.mark} />
      ))}
    </span>
  );
}

/**
 * The key to the marks, once at the foot of Season. With a keep goal's weeks
 * on the screen it names what the same shapes mean for a week too.
 */
export function RecordKey({ weeks }: { weeks: boolean }) {
  const key: [Mark, string][] = [
    ["reached", weeks ? "Reached, or a week held" : "Reached"],
    ["recorded", weeks ? "Recorded, not reached, or a week slipped" : "Recorded, not reached"],
    ["not_recorded", "Not recorded"],
    ["off", "Off day"],
  ];
  return (
    <ul
      aria-label="Key to the marks"
      className="flex flex-wrap gap-x-4 gap-y-1 px-1 text-xs text-muted"
    >
      {key.map(([mark, label]) => (
        <li key={mark} className="flex items-center gap-1.5">
          <MarkView mark={mark} />
          {label}
        </li>
      ))}
    </ul>
  );
}
