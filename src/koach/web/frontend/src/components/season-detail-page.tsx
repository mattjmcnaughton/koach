import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { apiFetch } from "../lib/api";
import { scheduleKeys } from "../lib/schedule";
import {
  type Goal,
  type Season,
  type SeasonDetail,
  dateRange,
  seasonKeys,
  seasonQueryOptions,
} from "../lib/seasons";
import { HistoryPage } from "./history-page";
import {
  GoalFields,
  type GoalFormValue,
  SeasonFields,
  type SeasonFormValue,
  seasonRequest,
} from "./season-fields";

export function SeasonDetailPage({ seasonId }: { seasonId: string }) {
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
        body: JSON.stringify(seasonRequest(form)),
      }),
    onSuccess: async () => {
      setEditing(false);
      await queryClient.invalidateQueries({ queryKey: seasonKeys.all });
      await queryClient.invalidateQueries({ queryKey: scheduleKeys.all });
    },
  });
  const select = useMutation({
    mutationFn: () =>
      apiFetch<Season>(`/api/v1/seasons/${seasonId}/select-current`, {
        method: "POST",
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: seasonKeys.all }),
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
        <Link className="text-link back-link" to="/seasons">
          All seasons
        </Link>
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
              <SeasonFields value={form} nameId="edit-season-name" onChange={setForm} />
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

        <GoalSection season={season.data} />
        <HistoryPage seasonId={season.data.id} />
      </div>
    </main>
  );
}

function GoalSection({ season }: { season: SeasonDetail }) {
  const queryClient = useQueryClient();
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
      await queryClient.invalidateQueries({ queryKey: seasonKeys.all });
    },
  });

  return (
    <section className="season-section" aria-labelledby="goals-heading">
      <h2 id="goals-heading">Goals and strategies</h2>
      {season.goals.length ? (
        <ul className="goal-list">
          {season.goals.map((goal) => (
            <GoalRow key={goal.id} goal={goal} />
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
        <GoalFields value={form} idPrefix="new-goal" onChange={setForm} />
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

function GoalRow({ goal }: { goal: Goal }) {
  const queryClient = useQueryClient();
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
      await queryClient.invalidateQueries({ queryKey: seasonKeys.all });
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
          <GoalFields value={form} idPrefix={`goal-${goal.id}`} onChange={setForm} />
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
