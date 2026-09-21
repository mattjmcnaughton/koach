import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { type FormEvent, useState } from "react";
import { apiFetch } from "../lib/api";
import type { Account } from "../lib/auth";
import {
  type Season,
  currentSeasonQueryOptions,
  seasonKeys,
  seasonsQueryOptions,
} from "../lib/seasons";
import { SeasonFields, type SeasonFormValue } from "./season-fields";

function localDate(timeZone: string): string {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date());
  const value = Object.fromEntries(parts.map((part) => [part.type, part.value]));
  return `${value.year}-${value.month}-${value.day}`;
}

function dateRange(season: Season): string {
  return season.ends_on ? `${season.starts_on} to ${season.ends_on}` : `${season.starts_on} onward`;
}

export function SeasonsPage({ account }: { account: Account }) {
  const queryClient = useQueryClient();
  const current = useQuery(currentSeasonQueryOptions);
  const seasons = useQuery(seasonsQueryOptions);
  const [form, setForm] = useState<SeasonFormValue>({
    name: "",
    starts_on: localDate(account.time_zone),
    ends_on: "",
  });
  const create = useMutation({
    mutationFn: () =>
      apiFetch<Season>("/api/v1/seasons", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: form.name,
          starts_on: form.starts_on,
          ends_on: form.ends_on || null,
        }),
      }),
    onSuccess: async () => {
      setForm({ name: "", starts_on: form.starts_on, ends_on: "" });
      await queryClient.invalidateQueries({ queryKey: seasonKeys.all });
    },
  });
  const select = useMutation({
    mutationFn: (seasonId: string) =>
      apiFetch<Season>(`/api/v1/seasons/${seasonId}/select-current`, {
        method: "POST",
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: seasonKeys.all }),
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    create.mutate();
  }

  if (current.isPending || seasons.isPending) {
    return <main className="journal-page">Loading seasons…</main>;
  }
  if (current.error || seasons.error) {
    return (
      <main className="journal-page">
        <p className="form-error" role="alert">
          {(current.error ?? seasons.error)?.message}
        </p>
      </main>
    );
  }

  return (
    <main className="journal-page">
      <div className="season-ledger">
        <section className="season-intro" aria-labelledby="seasons-heading">
          <p className="date-line">Health seasons</p>
          {current.data ? (
            <>
              <p className="season-status">Current season</p>
              <h1 id="seasons-heading">{current.data.name}</h1>
              <p className="lede">{dateRange(current.data)}</p>
              {current.data.goals.length ? (
                <ul className="goal-summary">
                  {current.data.goals.map((goal) => (
                    <li key={goal.id}>
                      <strong>{goal.description}</strong>
                      {goal.strategy ? <span>{goal.strategy}</span> : null}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="empty-note">Add goals to give this season direction.</p>
              )}
              <Link
                className="text-link"
                to="/seasons/$seasonId"
                params={{ seasonId: current.data.id }}
              >
                Review current season
              </Link>
            </>
          ) : (
            <>
              <h1 id="seasons-heading">Set the season you’re in.</h1>
              <p className="lede">
                Name this chapter, then add the changes and approaches that matter now.
              </p>
            </>
          )}
        </section>

        <section className="season-section" aria-labelledby="season-list-heading">
          <h2 id="season-list-heading">All seasons</h2>
          {seasons.data?.length ? (
            <ul className="season-list">
              {seasons.data.map((season) => (
                <li key={season.id}>
                  <div>
                    <Link to="/seasons/$seasonId" params={{ seasonId: season.id }}>
                      {season.name}
                    </Link>
                    <span>{dateRange(season)}</span>
                  </div>
                  {season.is_current ? (
                    <span className="current-mark">Current</span>
                  ) : (
                    <button
                      className="quiet-button"
                      type="button"
                      disabled={select.isPending}
                      onClick={() => select.mutate(season.id)}
                    >
                      Make current
                    </button>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <p className="empty-note">No seasons yet.</p>
          )}
          {select.error ? (
            <p className="form-error" role="alert">
              {select.error.message}
            </p>
          ) : null}
        </section>

        <section className="season-section" aria-labelledby="new-season-heading">
          <h2 id="new-season-heading">
            {seasons.data?.length ? "Start another season" : "Create your first season"}
          </h2>
          <form className="journal-form" onSubmit={submit}>
            <SeasonFields value={form} nameId="season-name" onChange={setForm} />
            {create.error ? (
              <p className="form-error" role="alert">
                {create.error.message}
              </p>
            ) : null}
            <button className="primary-button" type="submit" disabled={create.isPending}>
              {create.isPending ? "Creating…" : "Create season"}
            </button>
          </form>
        </section>
      </div>
    </main>
  );
}
