import { apiFetch } from "@/lib/api";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type Season, seasonSpan } from "./format";
import { ghostButton, secondaryButton } from "./ui";

// Other seasons on Season (SEA-1, UI-7): each by name and dates, with Make
// current. R2's T54 adds each season's goals and their status (SEA-10) here.
export function OtherSeasons({
  seasons,
  onStart,
}: {
  seasons: Season[];
  onStart?: () => void;
}) {
  const queryClient = useQueryClient();
  const make = useMutation({
    mutationFn: (id: string) =>
      apiFetch("/api/seasons/{season_id}/make-current", {
        method: "post",
        params: { season_id: id },
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["season"] }),
  });
  return (
    <section aria-labelledby="other-seasons" className="space-y-2 pt-3">
      <div className="flex min-h-11 items-center gap-2">
        <h2 id="other-seasons" className="min-w-0 flex-1 font-display text-lg font-semibold">
          Other seasons
        </h2>
        {onStart && (
          <button type="button" onClick={onStart} className={`${ghostButton} -mr-3`}>
            Start a new season
          </button>
        )}
      </div>
      {make.isError && (
        <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
          That didn't reach Koach. Try again.
        </p>
      )}
      {seasons.length === 0 ? (
        <p className="px-1 text-sm text-muted">None yet.</p>
      ) : (
        <>
          <ul className="space-y-2">
            {seasons.map((season) => (
              <li
                key={season.id}
                className="flex items-center justify-between gap-3 rounded-3xl bg-card p-4 shadow-soft"
              >
                <span className="min-w-0">
                  <span className="block font-display font-semibold">{season.name}</span>
                  <span className="block text-xs text-muted">{seasonSpan(season)}</span>
                </span>
                <button
                  type="button"
                  disabled={make.isPending}
                  onClick={() => make.mutate(season.id)}
                  aria-label={`Make ${season.name} current`}
                  className={`${secondaryButton} shrink-0`}
                >
                  Make current
                </button>
              </li>
            ))}
          </ul>
          <p className="px-1 text-xs text-muted">
            Making one current ends nothing and moves no entry.
          </p>
        </>
      )}
    </section>
  );
}
