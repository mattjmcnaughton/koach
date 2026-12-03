import { MAX_RULE, ruleFor, rulesKey, useRules, writeRule } from "@/features/progression/rules";
import { apiFetch } from "@/lib/api";
import { Chips, Field, Sheet, inputClass, saveLabel } from "@/ui";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { defaultSeasonName } from "./format";
import { blankToNull, useSave } from "./ui";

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
  const [name, setName] = useState(season?.name ?? defaultSeasonName(today));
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
      submitLabel={saveLabel(season ? "Save" : "Start season", save.isPending, save.error)}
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

// Adding a system picks the goals it serves with chips in the same sheet;
// once added, its goals change in place on its card (T75).
export function SystemSheet({
  goals,
  goalIds,
  system,
  onClose,
}: {
  goals: { id: string; title: string }[];
  goalIds: string[];
  system?: { id: string; title: string; when_where: string | null };
  onClose: () => void;
}) {
  const [id] = useState(() => system?.id ?? crypto.randomUUID());
  const [serves, setServes] = useState(goalIds);
  const [title, setTitle] = useState(system?.title ?? "");
  const [whenWhere, setWhenWhere] = useState(system?.when_where ?? "");
  const [removing, setRemoving] = useState(false);
  const queryClient = useQueryClient();
  const rules = useRules();
  const existing = ruleFor(rules.data?.rules, { system_id: id });
  // Untouched until typed in, so a rule that loads after the sheet opens stays.
  const [rule, setRule] = useState<string | null>(null);
  const [ruleId] = useState(() => crypto.randomUUID());
  const save = useSave(async () => {
    if (removing)
      return apiFetch("/api/systems/{system_id}", { method: "delete", params: { system_id: id } });
    const body = { title, when_where: blankToNull(whenWhere) };
    await (system
      ? apiFetch("/api/systems/{system_id}", { method: "patch", params: { system_id: id }, body })
      : apiFetch("/api/systems", { method: "post", body: { id, goal_ids: serves, ...body } }));
    if (rule !== null) {
      await writeRule(existing, { system_id: id }, rule, ruleId);
      await queryClient.invalidateQueries({ queryKey: rulesKey });
    }
  }, onClose);
  return (
    <Sheet
      title={removing ? "Remove this system?" : system ? "Edit system" : "Add system"}
      busy={save.isPending}
      error={save.error}
      submitLabel={saveLabel(
        removing ? "Remove system" : system ? "Save" : "Add system",
        save.isPending,
        save.error,
      )}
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
          {!system && <Chips legend="Serves" items={goals} chosen={serves} onChange={setServes} />}
          {rules.isError ? (
            <p className="text-sm text-muted">
              Koach couldn't load this system's progression rule. Close and open this again to
              change it.
            </p>
          ) : (
            <Field
              label="Progression rule (optional)"
              hint="Koach follows it this season. A rule on an exercise in a workout comes first."
            >
              {(fid) => (
                <textarea
                  id={fid}
                  value={rule ?? existing?.text ?? ""}
                  disabled={!rules.data}
                  maxLength={MAX_RULE}
                  rows={3}
                  onChange={(e) => setRule(e.target.value)}
                  className={`${inputClass} min-h-20 py-2`}
                  placeholder="Hold bench if a set falls short twice"
                />
              )}
            </Field>
          )}
        </>
      )}
    </Sheet>
  );
}
