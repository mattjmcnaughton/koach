import { SafeText } from "@/components/SafeText";
import { AGENT_NAME } from "@/features/conversation/conversation";
import { ApiError, apiFetch } from "@/lib/api";
import { inkTextButton, primaryButton } from "@/ui";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { MarkdownLine } from "./MarkdownLine";
import {
  type Offer,
  appliedOn,
  applyLabel,
  countLine,
  offerTitle,
  refusedWhy,
  shownLines,
} from "./offers";

const openOffer =
  "rounded-[4px_12px_12px_4px] border-l-[3px] border-l-plum bg-plum-soft px-3.5 py-3";

const isClosed = (error: unknown) => error instanceof ApiError && error.code === "offer_closed";

// Koach applies every offer, whichever agent made it.
function failure(error: unknown): string {
  if (error instanceof ApiError && error.code === "network_error")
    return `That didn't reach ${AGENT_NAME}. Nothing changed yet.`;
  if (error instanceof ApiError && error.code === "offer_closed")
    return "This offer is closed. Ask again for a fresh offer.";
  return `${AGENT_NAME} couldn't do that. Nothing changed yet.`;
}

/** An offer's lines, each with a plum dot, and the Markdown a line would save. */
function OfferLines({ lines }: { lines: Offer["lines"] }) {
  return (
    <ul className="space-y-1 text-xs text-ink">
      {lines.map((l) => (
        <li key={l.position} className="flex gap-2">
          <span className="mt-[7px] size-1 shrink-0 rounded-full bg-plum/60" aria-hidden="true" />
          <div className="min-w-0 flex-1">
            <span>{l.line}</span>
            {l.drafted && <MarkdownLine drafted={l.drafted} />}
          </div>
        </li>
      ))}
    </ul>
  );
}

function Check() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="size-3.5" fill="none">
      <path
        d="M5 12.5l4.5 4.5L19 7.5"
        stroke="currentColor"
        strokeWidth="2.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

/**
 * An offer at its Turn (TDD R2 9, PROP-3, PROP-6). One write is a card with its
 * line, a button that names the change, and Not now; several are a summary card with the title, up to 8
 * lines then "Show all", the count in plum and Apply and Not now. Settled, it
 * recedes to an inset that reads back its state. A failed Apply or Not now keeps
 * the card open with a red note and the same action again (NFR-3).
 * An external agent's offer reads the same; revoking the agent closes it to
 * "Closed: <name> was disconnected" (TDD R3 9, Q10 default).
 * Apply and Not now are the person's alone: their endpoints are PERSON_ONLY.
 */
export function OfferCard({
  offer,
  agentName,
  timeZone,
}: {
  offer: Offer;
  agentName: string;
  timeZone: string;
}) {
  const queryClient = useQueryClient();
  const [expanded, setExpanded] = useState(false);
  const [shownOffer, setShownOffer] = useState<Offer | null>(null);
  // The answer to Apply or Not now shows at once; the conversation re-reads behind it.
  const current = shownOffer && shownOffer.id === offer.id ? shownOffer : offer;
  const settle = (next: Offer) => {
    setShownOffer(next);
    // Applying can change anything an agent may write, so every read refreshes.
    void queryClient.invalidateQueries();
  };
  // Closed elsewhere, such as on another device: read it again, so the card shows how it stands.
  const onError = (error: unknown) => {
    if (isClosed(error)) void queryClient.invalidateQueries();
  };
  const apply = useMutation({
    mutationFn: () =>
      apiFetch("/api/offers/{offer_id}/apply", {
        method: "post",
        params: { offer_id: offer.id },
      }),
    onSuccess: (result) => settle(result.offer),
    onError,
  });
  const decline = useMutation({
    mutationFn: () =>
      apiFetch("/api/offers/{offer_id}/decline", {
        method: "post",
        params: { offer_id: offer.id },
      }),
    onSuccess: settle,
    onError,
  });
  const busy = apply.isPending || decline.isPending;
  const failed = apply.isError ? apply : decline.isError ? decline : null;

  const open = current.status === "open";
  const single = current.lines.length === 1;
  const title = offerTitle(current, agentName);
  const { lines, more } = shownLines(current, expanded);
  const label = single ? current.lines[0].line : title;

  return (
    <article
      aria-label={`Offer: ${label}`}
      data-offer={current.status}
      // Open, one plum-edged block; settled, it reads as history with no box (mock 6).
      className={open ? openOffer : undefined}
    >
      {single ? (
        <>
          <p className={`text-sm ${open ? "font-semibold" : "text-muted"}`}>
            {current.lines[0].line}
          </p>
          {current.lines[0].drafted && <MarkdownLine drafted={current.lines[0].drafted} />}
        </>
      ) : (
        <>
          <SafeText
            text={title}
            plain
            className={`text-sm font-semibold ${open ? "" : "text-muted"}`}
          />
          {lines.length > 0 && (
            <div className="mt-1.5">
              <OfferLines lines={lines} />
            </div>
          )}
          <p className="mt-1.5 flex flex-wrap items-center gap-x-1.5 text-xs">
            <span className={`font-semibold ${open ? "text-plum" : "text-muted"}`}>
              {countLine(current.counts)}
            </span>
            {more && (
              <button
                type="button"
                aria-expanded={expanded}
                onClick={() => setExpanded(!expanded)}
                className="tap-44 font-semibold text-pine-strong [@media(hover:hover)]:hover:underline"
              >
                {expanded ? "Hide the lines" : `Show all ${current.lines.length} lines`}
              </button>
            )}
          </p>
          {open && <p className="mt-0.5 text-xs text-muted">Nothing changes until you apply.</p>}
        </>
      )}
      {open && (
        <>
          {failed && (
            <p
              role="alert"
              className="mt-2 rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger"
            >
              {failure(failed.error)}
            </p>
          )}
          <div className="mt-2.5 flex gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => apply.mutate()}
              className={`${primaryButton} min-w-20`}
            >
              {apply.isError ? "Apply again" : applyLabel(current)}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => decline.mutate()}
              className={inkTextButton}
            >
              Not now
            </button>
          </div>
        </>
      )}
      {current.status === "applied" && (
        <p className="mt-1.5 flex items-center gap-1 text-xs font-semibold text-pine-strong">
          <Check />
          <span>
            Applied{current.decided_at ? ` ${appliedOn(current.decided_at, timeZone)}` : ""}
          </span>
        </p>
      )}
      {current.status === "declined" && (
        // History, not a control: plain muted words, as mock 6 reads it.
        <p className="mt-1.5 text-xs text-muted">
          {current.disconnected ? `Closed: ${agentName} was disconnected` : "You said not now"}
        </p>
      )}
      {current.status === "refused" && (
        <p className="mt-2 rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
          Nothing was applied.{" "}
          {current.refused_line ? `“${current.refused_line}” was refused. ` : ""}
          {refusedWhy(current.refused_code)} Ask again for a fresh offer.
        </p>
      )}
    </article>
  );
}

/** What a Turn has drafted so far: its lines, until the offer opens. */
export function DraftingCard({ offer }: { offer: Offer }) {
  return (
    <article aria-label="Offer being drafted" aria-busy="true" className={openOffer}>
      <OfferLines lines={offer.lines} />
      <p className="mt-1.5 text-xs text-muted">Nothing changes until you apply.</p>
    </article>
  );
}
