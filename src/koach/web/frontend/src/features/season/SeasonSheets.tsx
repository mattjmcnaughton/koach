import { apiFetch } from "@/lib/api";
import { useState } from "react";
import { Field, Sheet, blankToNull, inputClass, useSave } from "./ui";

export function SeasonSheet({
  season,
  today,
  onClose,
}: {
  season?: { id: string; name: string; starts_on: string; ends_on: string | null };
  today: string;
  onClose: () => void;
}) {
  const [id] = useState(() => season?.id ?? crypto.randomUUID());
  const [name, setName] = useState(season?.name ?? "");
  const [startsOn, setStartsOn] = useState(season?.starts_on ?? today);
  const [endsOn, setEndsOn] = useState(season?.ends_on ?? "");
  const save = useSave(
    () =>
      season
        ? apiFetch("/api/seasons/{season_id}", {
            method: "patch",
            params: { season_id: id },
            body: { name, starts_on: startsOn, ends_on: endsOn || null },
          })
        : apiFetch("/api/seasons", {
            method: "post",
            body: { id, name, starts_on: startsOn, ends_on: endsOn || null, current: true },
          }),
    onClose,
  );
  return (
    <Sheet
      title={season ? "Edit season" : "Start a season"}
      busy={save.isPending}
      error={save.error}
      submitLabel={season ? "Save" : "Start season"}
      onSubmit={() => save.mutate()}
      onClose={onClose}
    >
      <Field label="Name">
        {(fid) => (
          <input
            id={fid}
            value={name}
            onChange={(e) => setName(e.target.value)}
            className={inputClass}
            placeholder="Winter strength"
          />
        )}
      </Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Starts">
          {(fid) => (
            <input
              id={fid}
              type="date"
              value={startsOn}
              onChange={(e) => setStartsOn(e.target.value)}
              className={inputClass}
            />
          )}
        </Field>
        <Field label="Ends (optional)">
          {(fid) => (
            <input
              id={fid}
              type="date"
              value={endsOn}
              onChange={(e) => setEndsOn(e.target.value)}
              className={inputClass}
            />
          )}
        </Field>
      </div>
      {!season && <p className="text-xs text-muted">It becomes your current season.</p>}
    </Sheet>
  );
}

export function SystemSheet({
  goalId,
  system,
  onClose,
}: {
  goalId: string;
  system?: { id: string; title: string; when_where: string | null };
  onClose: () => void;
}) {
  const [id] = useState(() => system?.id ?? crypto.randomUUID());
  const [title, setTitle] = useState(system?.title ?? "");
  const [whenWhere, setWhenWhere] = useState(system?.when_where ?? "");
  const [removing, setRemoving] = useState(false);
  const save = useSave(() => {
    if (removing)
      return apiFetch("/api/systems/{system_id}", { method: "delete", params: { system_id: id } });
    const body = { title, when_where: blankToNull(whenWhere) };
    return system
      ? apiFetch("/api/systems/{system_id}", { method: "patch", params: { system_id: id }, body })
      : apiFetch("/api/systems", { method: "post", body: { id, goal_id: goalId, ...body } });
  }, onClose);
  return (
    <Sheet
      title={removing ? "Remove this system?" : system ? "Edit system" : "Add system"}
      busy={save.isPending}
      error={save.error}
      submitLabel={removing ? "Remove system" : system ? "Save" : "Add system"}
      onSubmit={() => save.mutate()}
      onClose={removing ? () => setRemoving(false) : onClose}
      remove={
        system && !removing
          ? { label: "Remove system", onClick: () => setRemoving(true) }
          : undefined
      }
    >
      {removing ? (
        <p className="text-sm">
          It and its habits end today. Earlier days and weeks still show them.
        </p>
      ) : (
        <>
          <Field label="System">
            {(fid) => (
              <input
                id={fid}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className={inputClass}
                placeholder="Lift twice a week"
              />
            )}
          </Field>
          <Field label="When and where (optional)">
            {(fid) => (
              <input
                id={fid}
                value={whenWhere}
                onChange={(e) => setWhenWhere(e.target.value)}
                className={inputClass}
                placeholder="Mon and Thu at 7, before work"
              />
            )}
          </Field>
        </>
      )}
    </Sheet>
  );
}
