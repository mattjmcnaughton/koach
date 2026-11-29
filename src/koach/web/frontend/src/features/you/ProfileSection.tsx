import { ApiError, type ApiResult, apiFetch } from "@/lib/api";
import {
  type UseMutationResult,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useState } from "react";

type Profile = ApiResult<"/api/profile">;
type Units = Profile["units"];
type ProfileChange = Pick<Profile, "time_zone" | "units">;

const unitChoices: { value: Units; label: string; hint: string }[] = [
  { value: "us", label: "US", hint: "lb, in, mi, fl oz" },
  { value: "metric", label: "Metric", hint: "kg, cm, km, ml" },
];

function zonesWith(current: string): string[] {
  const zones = Intl.supportedValuesOf("timeZone");
  return zones.includes(current) ? zones : [current, ...zones].sort();
}

// The time zone and units (ACC-3 in part). Changing the zone changes which day is
// today from now on; nothing already recorded moves (NFR-5).
export function ProfileSection() {
  const profile = useQuery({
    queryKey: ["profile"],
    queryFn: () => apiFetch("/api/profile"),
  });
  // Here rather than in the form, so "Saved." outlives the form's remount.
  const queryClient = useQueryClient();
  const save = useMutation({
    mutationFn: (body: ProfileChange) => apiFetch("/api/profile", { method: "patch", body }),
    onSuccess: (result) => queryClient.setQueryData(["profile"], result),
  });
  return (
    <section
      aria-labelledby="profile-title"
      className="space-y-4 rounded-3xl bg-card p-4 shadow-soft"
    >
      <h2 id="profile-title" className="font-display text-lg font-semibold">
        Profile
      </h2>
      {profile.data ? (
        // Keyed on the saved values, so newer ones from the server (a change made on
        // another device) replace the form instead of leaving a stale draft to save.
        <ProfileForm
          key={`${profile.data.time_zone} ${profile.data.units}`}
          saved={profile.data}
          save={save}
        />
      ) : profile.isError ? (
        <div
          role="alert"
          className="space-y-2 rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger"
        >
          <p>Koach couldn't load your profile.</p>
          <button
            type="button"
            onClick={() => profile.refetch()}
            className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
          >
            Load again
          </button>
        </div>
      ) : (
        <p className="text-sm text-muted">Loading your profile…</p>
      )}
    </section>
  );
}

function ProfileForm({
  saved,
  save,
}: { saved: Profile; save: UseMutationResult<Profile, Error, ProfileChange> }) {
  const [draft, setDraft] = useState(saved);
  const changed = draft.time_zone !== saved.time_zone || draft.units !== saved.units;

  return (
    <form
      className="space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        // Only what this form edits: the profile also carries the agent mode.
        save.mutate({ time_zone: draft.time_zone, units: draft.units });
      }}
    >
      <div className="space-y-1.5">
        <label htmlFor="time-zone" className="block text-sm font-semibold">
          Time zone
        </label>
        <select
          id="time-zone"
          value={draft.time_zone}
          onChange={(event) => setDraft({ ...draft, time_zone: event.target.value })}
          className="block min-h-11 w-full rounded-xl border border-edge bg-card px-3 text-base text-ink"
        >
          {zonesWith(draft.time_zone).map((zone) => (
            <option key={zone} value={zone}>
              {zone.replace(/_/g, " ")}
            </option>
          ))}
        </select>
        <p className="text-xs text-muted">
          Decides which day is today. What you've already recorded keeps its date.
        </p>
      </div>

      <fieldset className="space-y-1.5">
        <legend className="mb-1.5 text-sm font-semibold">Units</legend>
        <div className="grid grid-cols-2 gap-2">
          {unitChoices.map((choice) => (
            // The radio covers its whole card, so the tap target is the card.
            <label
              key={choice.value}
              className="relative flex min-h-11 flex-col justify-center rounded-xl border border-edge bg-card px-3 py-2 text-ink transition-colors hover:bg-cream has-[:checked]:border-pine has-[:checked]:bg-pine-soft has-[:checked]:text-pine-strong"
            >
              <input
                type="radio"
                name="units"
                value={choice.value}
                checked={draft.units === choice.value}
                onChange={() => setDraft({ ...draft, units: choice.value })}
                className="absolute inset-0 size-full cursor-pointer appearance-none rounded-xl"
              />
              <span className="text-sm font-semibold">{choice.label}</span>
              <span className="text-xs text-muted">{choice.hint}</span>
            </label>
          ))}
        </div>
        <p className="text-xs text-muted">How Koach shows amounts. Nothing stored changes.</p>
      </fieldset>

      {save.isError && (
        <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
          {save.error instanceof ApiError && save.error.status === 422
            ? "Koach doesn't know that time zone. Choose another."
            : "That didn't reach Koach. Your choices are still here."}
        </p>
      )}
      {save.isSuccess && !changed && (
        <output className="block text-sm text-pine-strong">Saved.</output>
      )}
      <div className="flex justify-end">
        <button
          type="submit"
          disabled={!changed || save.isPending}
          className="inline-flex min-h-11 items-center justify-center rounded-2xl bg-pine px-5 text-sm font-semibold text-white transition-[background-color,transform] hover:bg-pine-strong active:scale-[0.98] disabled:opacity-50"
        >
          {save.isPending ? "Saving…" : save.isError ? "Save again" : "Save"}
        </button>
      </div>
    </form>
  );
}
