import { type ApiResult, apiFetch } from "@/lib/api";
import { Icon, ghostButton, secondaryButton } from "@/ui";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { type Units, seasonSpan, shortDate } from "./format";
import { goalStatusLine, goalStatusTone } from "./goalStatus";

export type ListedSeason = ApiResult<"/api/seasons">["seasons"][number];

// Other seasons on Season (SEA-1, SEA-10, UI-7): one row that opens to each by
// name and dates, with its goals and how each stands, and Make current. A
// goal's status reads as of the season's end date once it has passed, otherwise today (TDD R2 Q14); the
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
  const [open, setOpen] = useState(false);
  const earlier = seasons.length === 0 ? "None yet" : `${seasons.length} more`;
  return (
    <section aria-labelledby="other-seasons" className="pt-2">
      <div className="flex items-center gap-2 border-y border-line">
        <h2 id="other-seasons" className="min-w-0 flex-1">
          <button
            type="button"
            aria-expanded={open}
            aria-controls="other-seasons-list"
            onClick={() => setOpen(!open)}
            className="flex min-h-14 w-full items-center gap-3 text-left text-sm font-semibold [@media(hover:hover)]:hover:text-pine-strong"
          >
            <span className="flex-1">Other seasons</span>
            <span className="text-xs font-normal text-muted">{earlier}</span>
            <Icon
              name="right"
              className={`size-4 text-faint transition-transform duration-200 ease-out ${open ? "rotate-90" : ""}`}
            />
          </button>
        </h2>
        {onStart && (
          <button type="button" onClick={onStart} className={`${ghostButton} -mr-2.5`}>
            Start a new season
          </button>
        )}
      </div>
      <div id="other-seasons-list" hidden={!open} className="space-y-2 pt-3">
        {make.isError && (
          <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
            That didn't reach Koach. Try again.
          </p>
        )}
        {seasons.length === 0 ? (
          <p className="text-sm text-muted">None yet.</p>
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
            <p className="text-xs text-muted">
              Making one current ends nothing and moves no entry.
            </p>
          </>
        )}
      </div>
    </section>
  );
}
