import { useConversationOpener, useTell } from "@/components/TellKoach";
import { AGENT_NAME } from "@/features/conversation/conversation";
import { Icon, secondaryButton } from "@/ui";
import { elapsed } from "./live";

export type Rest = { endsAt: number; next: string | null };

/**
 * The workout's one bottom bar, in place of the tabs (A8, B4): the rest timer
 * while resting, otherwise the rest that follows this set and Koach.
 */
export function WorkoutBar({
  rest,
  now,
  restAfter,
  nextLabel,
  onRest,
}: {
  rest: Rest | null;
  now: number;
  restAfter: number | null;
  nextLabel: string | null;
  onRest: (update: (rest: Rest | null) => Rest | null) => void;
}) {
  const { open } = useConversationOpener();
  const { pending, failure } = useTell();
  const bar =
    "fixed inset-x-0 bottom-0 z-20 pb-safe md:sticky md:bottom-4 md:mx-auto md:max-w-5xl md:rounded-2xl md:pb-0";
  if (rest) {
    return (
      <div aria-live="polite" className={`${bar} bg-pine text-on-pine md:shadow-pop`}>
        <div className="mx-auto flex min-h-16 max-w-lg items-center gap-2 px-4 py-2 md:max-w-none">
          <div className="min-w-0 flex-1">
            <p className="text-title font-semibold tabular-nums" aria-label="Rest left">
              {elapsed(new Date(now).toISOString(), rest.endsAt)}
            </p>
            <p className="truncate text-sm opacity-80">
              Rest{rest.next ? ` · next: ${rest.next}` : " before the next set"}
            </p>
          </div>
          {(
            [
              ["minus", -15],
              ["plus", 15],
            ] as const
          ).map(([icon, by]) => (
            <button
              key={icon}
              type="button"
              aria-label={by < 0 ? "15 seconds less rest" : "15 seconds more rest"}
              onClick={() => onRest((r) => (r ? { ...r, endsAt: r.endsAt + by * 1000 } : r))}
              className="inline-flex min-h-11 w-14 items-center justify-center gap-0.5 rounded-2xl bg-on-pine/15 text-sm font-semibold tabular-nums active:scale-95"
            >
              <Icon name={icon} />
              15
            </button>
          ))}
          <button
            type="button"
            onClick={() => onRest(() => null)}
            className="min-h-11 rounded-2xl bg-on-pine px-3.5 text-sm font-semibold text-pine active:scale-95"
          >
            Skip
          </button>
        </div>
      </div>
    );
  }
  const failed = !pending && failure;
  return (
    <div className={`${bar} border-t border-line bg-card md:border md:shadow-pop`}>
      <div className="mx-auto flex min-h-16 max-w-lg items-center gap-3 px-4 py-2 md:max-w-none">
        <div className="min-w-0 flex-1">
          {restAfter ? (
            <>
              <p className="text-sm text-muted">Rest after this set</p>
              <p className="font-semibold tabular-nums">
                {elapsed(new Date(0).toISOString(), restAfter * 1000)}
              </p>
            </>
          ) : (
            <p className="truncate text-sm text-muted">
              {nextLabel ? `Next: ${nextLabel}` : "Every set is in"}
            </p>
          )}
        </div>
        <button
          type="button"
          aria-haspopup="dialog"
          onClick={() => open()}
          className={`${secondaryButton} text-plum`}
        >
          {/* As on the Koach tab: a dot while it answers, a "!" when a send failed. */}
          {failed ? (
            <span
              aria-hidden="true"
              className="grid size-4 place-items-center rounded-full bg-danger text-[0.625rem] leading-none font-bold text-card"
            >
              !
            </span>
          ) : (
            <span
              aria-hidden="true"
              className={`size-2 rounded-full bg-plum ${pending ? "animate-pulse" : ""}`}
            />
          )}
          {AGENT_NAME}
          {pending && <span className="text-xs font-medium text-muted">answering…</span>}
          {failed && <span className="text-xs font-semibold text-danger">Not sent</span>}
        </button>
      </div>
    </div>
  );
}
