import { useConversationOpener } from "@/components/TellKoach";
import { apiFetch } from "@/lib/api";
import { useQuery } from "@tanstack/react-query";

/**
 * Today's offer line (UI-2, TDD R2 9): one plum line while any offer is open,
 * between the plan items and the habits, with no count (Q15 default), naming
 * that offer's agent: "Claude has an offer" (TDD R3 Q4 default). It opens
 * the conversation at the newest open offer's Turn, ringed. Nothing on Today
 * shows what the offer would change (design.md, Offered vs. changed).
 */
export function OfferLine() {
  const { open } = useConversationOpener();
  const newest = useQuery({
    queryKey: ["offers", "open"],
    queryFn: () => apiFetch("/api/offers", { query: { status: "open", limit: "1" } }),
    select: (data) => data.offers[0] ?? null,
  });
  const offer = newest.data;
  if (!offer) return null;
  return (
    <button
      type="button"
      aria-haspopup="dialog"
      onClick={() => open({ turnId: offer.turn_id, at: offer.created_at })}
      className="flex min-h-12 w-full items-center gap-2.5 rounded-2xl bg-plum-soft px-4 text-left text-sm font-semibold text-plum [@media(hover:hover)]:hover:bg-plum-soft/70"
    >
      <span className="size-2 shrink-0 rounded-full bg-plum" aria-hidden="true" />
      <span className="flex-1">{offer.agent_name} has an offer</span>
      <svg viewBox="0 0 24 24" aria-hidden="true" className="size-4" fill="none">
        <path
          d="M9 6l6 6-6 6"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    </button>
  );
}
