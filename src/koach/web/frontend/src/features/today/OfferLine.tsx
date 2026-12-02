import { useConversationOpener } from "@/components/TellKoach";
import { apiFetch } from "@/lib/api";
import { useQuery } from "@tanstack/react-query";

/**
 * Today's offer line (UI-2, TDD R2 9): one plum line while any offer is open,
 * between the plan items and the habits. With one, it names that offer's
 * agent ("Claude has an offer") and opens its conversation at its Turn,
 * ringed. With several, "2 open offers" opens the list filtered to open offers
 * across every conversation (T81). Nothing on Today shows what an offer would
 * change (design.md, Offered vs. changed).
 */
export function OfferLine() {
  const { open, openList } = useConversationOpener();
  const offers = useQuery({
    queryKey: ["offers", "open"],
    queryFn: () => apiFetch("/api/offers", { query: { status: "open", limit: "50" } }),
    select: (data) => data.offers,
  });
  const found = offers.data ?? [];
  if (found.length === 0) return null;
  const [newest] = found;
  const one = found.length === 1;
  return (
    <button
      type="button"
      aria-haspopup="dialog"
      onClick={() =>
        one
          ? open({
              turnId: newest.turn_id,
              at: newest.created_at,
              conversationId: newest.conversation_id,
            })
          : openList("offers")
      }
      className="flex min-h-12 w-full items-center gap-2.5 rounded-2xl bg-plum-soft px-4 text-left text-sm font-semibold text-plum [@media(hover:hover)]:hover:bg-plum-soft/70"
    >
      <span className="size-2 shrink-0 rounded-full bg-plum" aria-hidden="true" />
      <span className="flex-1">
        {one ? `${newest.agent_name} has an offer` : `${found.length} open offers`}
      </span>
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
