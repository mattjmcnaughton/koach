import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";
import { apiFetch } from "../lib/api";
import type { Account } from "../lib/auth";
import {
  type Goal,
  type Season,
  type SeasonDetail,
  currentSeasonQueryOptions,
  seasonKeys,
  seasonQueryOptions,
  seasonsQueryOptions,
} from "../lib/seasons";

interface SeasonFormValue {
  name: string;
  starts_on: string;
  ends_on: string;
}

interface GoalFormValue {
  description: string;
  strategy: string;
}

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

function seasonBody(value: SeasonFormValue) {
  return {
    name: value.name,
    starts_on: value.starts_on,
    ends_on: value.ends_on || null,
  };
}

function dateRange(season: Season): string {
  return season.ends_on ? `${season.starts_on} to ${season.ends_on}` : `${season.starts_on} onward`;
}

async function refreshSeasons(queryClient: ReturnType<typeof useQueryClient>) {
  await queryClient.invalidateQueries({ queryKey: seasonKeys.all });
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
        body: JSON.stringify(seasonBody(form)),
      }),
    onSuccess: async () => {
      setForm({ name: "", starts_on: form.starts_on, ends_on: "" });
      await refreshSeasons(queryClient);
    },
  });
  const select = useMutation({
    mutationFn: (seasonId: string) =>
      apiFetch<Season>(`/api/v1/seasons/${seasonId}/select-current`, {
        method: "POST",
      }),
    onSuccess: () => refreshSeasons(queryClient),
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
              <a className="text-link" href={`/seasons/${current.data.id}`}>
                Review current season
              </a>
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
                    <a href={`/seasons/${season.id}`}>{season.name}</a>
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
            <label htmlFor="season-name">Season name</label>
            <input
              id="season-name"
              maxLength={120}
              value={form.name}
              onChange={(event) => setForm({ ...form, name: event.target.value })}
              required
            />
            <div className="date-fields">
              <label>
                Start date
                <input
                  type="date"
                  value={form.starts_on}
                  onChange={(event) => setForm({ ...form, starts_on: event.target.value })}
                  required
                />
              </label>
              <label>
                End date (optional)
                <input
                  type="date"
                  value={form.ends_on}
                  onChange={(event) => setForm({ ...form, ends_on: event.target.value })}
                />
              </label>
            </div>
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

export function SeasonDetailPage({
  account: _account,
  seasonId,
}: {
  account: Account;
  seasonId: string;
}) {
  const queryClient = useQueryClient();
  const season = useQuery(seasonQueryOptions(seasonId));
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState<SeasonFormValue>({
    name: "",
    starts_on: "",
    ends_on: "",
  });
  useEffect(() => {
    if (season.data && !editing) {
      setForm({
        name: season.data.name,
        starts_on: season.data.starts_on,
        ends_on: season.data.ends_on ?? "",
      });
    }
  }, [season.data, editing]);
  const update = useMutation({
    mutationFn: () =>
      apiFetch<Season>(`/api/v1/seasons/${seasonId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(seasonBody(form)),
      }),
    onSuccess: async () => {
      setEditing(false);
      await refreshSeasons(queryClient);
    },
  });
  const select = useMutation({
    mutationFn: () =>
      apiFetch<Season>(`/api/v1/seasons/${seasonId}/select-current`, {
        method: "POST",
      }),
    onSuccess: () => refreshSeasons(queryClient),
  });

  if (season.isPending) return <main className="journal-page">Loading season…</main>;
  if (season.error) {
    return (
      <main className="journal-page">
        <p className="form-error" role="alert">
          {season.error.message}
        </p>
      </main>
    );
  }

  return (
    <main className="journal-page">
      <div className="season-ledger">
        <a className="text-link back-link" href="/seasons">
          All seasons
        </a>
        <section className="season-intro">
          <p className="season-status">
            {season.data.is_current ? "Current season" : "Previous season"}
          </p>
          <h1>{season.data.name}</h1>
          <p className="lede">{dateRange(season.data)}</p>
          <div className="inline-actions">
            <button className="quiet-button" type="button" onClick={() => setEditing(true)}>
              Edit season
            </button>
            {!season.data.is_current ? (
              <button
                className="primary-button"
                type="button"
                disabled={select.isPending}
                onClick={() => select.mutate()}
              >
                Make current
              </button>
            ) : null}
          </div>
          {select.error ? (
            <p className="form-error" role="alert">
              {select.error.message}
            </p>
          ) : null}
        </section>

        {editing ? (
          <section className="season-section" aria-labelledby="edit-season-heading">
            <h2 id="edit-season-heading">Edit season</h2>
            <form
              className="journal-form"
              onSubmit={(event) => {
                event.preventDefault();
                update.mutate();
              }}
            >
              <label htmlFor="edit-season-name">Season name</label>
              <input
                id="edit-season-name"
                value={form.name}
                maxLength={120}
                onChange={(event) => setForm({ ...form, name: event.target.value })}
                required
              />
              <div className="date-fields">
                <label>
                  Start date
                  <input
                    type="date"
                    value={form.starts_on}
                    onChange={(event) => setForm({ ...form, starts_on: event.target.value })}
                    required
                  />
                </label>
                <label>
                  End date (optional)
                  <input
                    type="date"
                    value={form.ends_on}
                    onChange={(event) => setForm({ ...form, ends_on: event.target.value })}
                  />
                </label>
              </div>
              {update.error ? (
                <p className="form-error" role="alert">
                  {update.error.message}
                </p>
              ) : null}
              <div className="inline-actions">
                <button className="primary-button" type="submit" disabled={update.isPending}>
                  Save season
                </button>
                <button className="quiet-button" type="button" onClick={() => setEditing(false)}>
                  Cancel season edit
                </button>
              </div>
            </form>
          </section>
        ) : null}

        <GoalSection season={season.data} queryClient={queryClient} />
      </div>
    </main>
  );
}

function GoalSection({
  season,
  queryClient,
}: {
  season: SeasonDetail;
  queryClient: ReturnType<typeof useQueryClient>;
}) {
  const [form, setForm] = useState<GoalFormValue>({ description: "", strategy: "" });
  const create = useMutation({
    mutationFn: () =>
      apiFetch<Goal>(`/api/v1/seasons/${season.id}/goals`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(form),
      }),
    onSuccess: async () => {
      setForm({ description: "", strategy: "" });
      await refreshSeasons(queryClient);
    },
  });

  return (
    <section className="season-section" aria-labelledby="goals-heading">
      <h2 id="goals-heading">Goals and strategies</h2>
      {season.goals.length ? (
        <ul className="goal-list">
          {season.goals.map((goal) => (
            <GoalRow key={goal.id} goal={goal} queryClient={queryClient} />
          ))}
        </ul>
      ) : (
        <p className="empty-note">No goals yet. Add the first change you want to make.</p>
      )}
      <form
        className="journal-form compact-form"
        onSubmit={(event) => {
          event.preventDefault();
          create.mutate();
        }}
      >
        <h3>Add a goal</h3>
        <label htmlFor="new-goal-description">Goal</label>
        <input
          id="new-goal-description"
          maxLength={500}
          value={form.description}
          onChange={(event) => setForm({ ...form, description: event.target.value })}
          required
        />
        <label htmlFor="new-goal-strategy">Strategy (optional)</label>
        <textarea
          id="new-goal-strategy"
          maxLength={2000}
          value={form.strategy}
          onChange={(event) => setForm({ ...form, strategy: event.target.value })}
        />
        {create.error ? (
          <p className="form-error" role="alert">
            {create.error.message}
          </p>
        ) : null}
        <button className="primary-button" type="submit" disabled={create.isPending}>
          Add goal
        </button>
      </form>
    </section>
  );
}

function GoalRow({
  goal,
  queryClient,
}: {
  goal: Goal;
  queryClient: ReturnType<typeof useQueryClient>;
}) {
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState<GoalFormValue>({
    description: goal.description,
    strategy: goal.strategy ?? "",
  });
  const update = useMutation({
    mutationFn: () =>
      apiFetch<Goal>(`/api/v1/seasons/${goal.season_id}/goals/${goal.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(form),
      }),
    onSuccess: async () => {
      setEditing(false);
      await refreshSeasons(queryClient);
    },
  });

  if (editing) {
    return (
      <li>
        <form
          className="journal-form compact-form"
          onSubmit={(event) => {
            event.preventDefault();
            update.mutate();
          }}
        >
          <label htmlFor={`goal-description-${goal.id}`}>Goal</label>
          <input
            id={`goal-description-${goal.id}`}
            maxLength={500}
            value={form.description}
            onChange={(event) => setForm({ ...form, description: event.target.value })}
            required
          />
          <label htmlFor={`goal-strategy-${goal.id}`}>Strategy (optional)</label>
          <textarea
            id={`goal-strategy-${goal.id}`}
            maxLength={2000}
            value={form.strategy}
            onChange={(event) => setForm({ ...form, strategy: event.target.value })}
          />
          {update.error ? (
            <p className="form-error" role="alert">
              {update.error.message}
            </p>
          ) : null}
          <div className="inline-actions">
            <button className="primary-button" type="submit" disabled={update.isPending}>
              Save goal
            </button>
            <button
              className="quiet-button"
              type="button"
              onClick={() => {
                setForm({
                  description: goal.description,
                  strategy: goal.strategy ?? "",
                });
                setEditing(false);
              }}
            >
              Cancel goal edit
            </button>
          </div>
        </form>
      </li>
    );
  }

  return (
    <li>
      <div>
        <strong>{goal.description}</strong>
        <p>{goal.strategy ?? "No strategy yet."}</p>
      </div>
      <button
        className="quiet-button"
        type="button"
        aria-label={`Edit ${goal.description}`}
        onClick={() => setEditing(true)}
      >
        Edit
      </button>
    </li>
  );
}
