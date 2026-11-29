import { type ApiResult, apiFetch } from "@/lib/api";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type Units, seasonSpan, shortDate } from "./format";
import { goalStatusLine, goalStatusTone } from "./goalStatus";
import { ghostButton, secondaryButton } from "./ui";

export type ListedSeason = ApiResult<"/api/seasons">["seasons"][number];

// Other seasons on Season (SEA-1, SEA-10, UI-7): each by name and dates, with
// its goals and how each stands, and Make current. A goal's status reads as of
// the season's end date once it has passed, otherwise today (TDD R2 Q14); the
// server works it out, in the same read as the list.
export function OtherSeasons({
  seasons,
  units,
  today,
  onStart,
}: {
  seasons: ListedSeason[];
  units: Units;
  today: string;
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
              <li key={season.id}>
                <article aria-label={season.name} className="rounded-3xl bg-card p-4 shadow-soft">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <h3 className="font-display font-semibold">{season.name}</h3>
                      <p className="text-xs text-muted">{seasonSpan(season)}</p>
                    </div>
                    <button
                      type="button"
                      disabled={make.isPending}
                      onClick={() => make.mutate(season.id)}
                      aria-label={`Make ${season.name} current`}
                      className={`${secondaryButton} -mt-1 shrink-0`}
                    >
                      Make current
                    </button>
                  </div>
                  {season.goals.length === 0 ? (
                    <p className="mt-2 text-sm text-muted">No goals</p>
                  ) : (
                    <>
                      <ul className="mt-2 divide-y divide-line">
                        {season.goals.map(({ goal, status }) => (
                          <li key={goal.id} className="py-2">
                            <p className="text-sm">{goal.title}</p>
                            <p
                              className={`text-xs font-semibold tabular-nums ${goalStatusTone(status)}`}
                            >
                              {goalStatusLine(goal, status, units)}
                            </p>
                          </li>
                        ))}
                      </ul>
                      {season.ends_on && season.ends_on < today && (
                        <p className="text-xs text-muted">
                          As of {shortDate(season.as_of)}, its last day
                        </p>
                      )}
                    </>
                  )}
                </article>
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
