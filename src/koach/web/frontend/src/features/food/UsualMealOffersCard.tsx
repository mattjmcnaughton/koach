import { apiFetch } from "@/lib/api";
import { FailureNote } from "@/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

// How long Koach waits, after Yes or Not now on a usual meal offer, before it
// offers the same foods again. The person's alone (PERSON_ONLY); 12 weeks by
// default, and "Never again" is null.
const CHOICES: { weeks: number | null; label: string }[] = [
  { weeks: 4, label: "After 4 weeks" },
  { weeks: 12, label: "After 12 weeks" },
  { weeks: 26, label: "After 26 weeks" },
  { weeks: null, label: "Never again" },
];

const key = ["usual-meal-offers"];

export function UsualMealOffersCard() {
  const queryClient = useQueryClient();
  const offers = useQuery({
    queryKey: key,
    queryFn: () => apiFetch("/api/usual-meal-offers"),
  });
  const save = useMutation({
    mutationFn: (weeks: number | null) =>
      apiFetch("/api/usual-meal-offers", { method: "put", body: { back_off_weeks: weeks } }),
    onSuccess: (saved) => queryClient.setQueryData(key, saved),
  });
  const current = save.isPending ? save.variables : offers.data?.back_off_weeks;
  const known = CHOICES.some((c) => c.weeks === current);
  return (
    <section aria-labelledby="usual-offers-title" className="rounded-3xl bg-card p-4 shadow-soft">
      <h2 id="usual-offers-title" className="text-sm font-semibold">
        Meals you keep eating
      </h2>
      <p className="mt-1 text-sm text-muted">
        Each Monday morning Koach looks at the last 6 weeks and offers a meal you've eaten 4 or more
        times as a usual meal.
      </p>
      <label htmlFor="usual-offers-again" className="mt-3 block text-sm font-semibold">
        Offer the same meal again
      </label>
      <select
        id="usual-offers-again"
        disabled={!offers.data || save.isPending}
        value={String(current ?? "never")}
        onChange={(event) =>
          save.mutate(event.target.value === "never" ? null : Number(event.target.value))
        }
        className="mt-1 block min-h-11 w-full rounded-xl border border-edge bg-card px-3 text-base text-ink"
      >
        {CHOICES.map((c) => (
          <option key={c.label} value={String(c.weeks ?? "never")}>
            {c.label}
          </option>
        ))}
        {offers.data && !known && current != null && (
          <option value={String(current)}>After {current} weeks</option>
        )}
      </select>
      <p className="mt-1 text-xs text-muted">
        Counted from when you saved it or tapped Not now. A meal you keep as a usual meal is never
        offered again.
      </p>
      {(offers.isError || save.isError) && (
        <FailureNote>That didn't reach Koach. Try again.</FailureNote>
      )}
    </section>
  );
}
