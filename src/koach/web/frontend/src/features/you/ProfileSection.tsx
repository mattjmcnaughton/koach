import { todayIn } from "@/features/log/measurements";
import { ApiError, type ApiResult, apiFetch } from "@/lib/api";
import type { components } from "@/lib/api.gen";
import {
  type UseMutationResult,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useState } from "react";
import { HomeCityRow } from "./HomeCityRow";
import { CalorieInputs } from "./calories/CalorieInputs";
import { type CalorieDraft, aimValue, draftOf, heightChange } from "./calories/calories";

type Profile = ApiResult<"/api/profile">;
type Units = Profile["units"];
type ProfileChange = components["schemas"]["ProfileIn"];

const unitChoices: { value: Units; label: string; hint: string }[] = [
  { value: "us", label: "US", hint: "lb, in, mi, fl oz" },
  { value: "metric", label: "Metric", hint: "kg, cm, km, ml" },
];

function zonesWith(current: string): string[] {
  const zones = Intl.supportedValuesOf("timeZone");
  return zones.includes(current) ? zones : [current, ...zones].sort();
}

// The time zone and units, and what the calorie estimate needs (ACC-3). Changing the
// zone changes which day is today from now on; nothing already recorded moves (NFR-5).
export function ProfileSection() {
  const profile = useQuery({
    queryKey: ["profile"],
    queryFn: () => apiFetch("/api/profile"),
  });
  // Here rather than in the form, so "Saved." outlives the form's remount.
  const queryClient = useQueryClient();
  const save = useMutation({
    mutationFn: (body: ProfileChange) => apiFetch("/api/profile", { method: "patch", body }),
    onSuccess: (result) => {
      queryClient.setQueryData(["profile"], result);
      // Maintenance calories are worked out from the profile on every read.
      queryClient.invalidateQueries({ queryKey: ["calorie-target"] });
    },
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
        <>
          {/* Saved on its own from its sheet, so it sits outside the form. */}
          <HomeCityRow place={profile.data.home_place} />
          {/* Keyed on the saved values, so newer ones from the server (a change made on
          another device) replace the form instead of leaving a stale draft to save. The
          home city is left out: setting it keeps what is being typed here. */}
          <ProfileForm
            key={JSON.stringify({ ...profile.data, home_place: null })}
            saved={profile.data}
            save={save}
          />
        </>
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

/** Only what changed: the profile also carries the agent mode. Null clears an input. */
function changesOf(
  draft: { time_zone: string; units: Units; calories: CalorieDraft },
  saved: Profile,
): ProfileChange | "invalid" {
  const before = draftOf(saved);
  const after = draft.calories;
  const body: ProfileChange = {};
  if (draft.time_zone !== saved.time_zone) body.time_zone = draft.time_zone;
  if (draft.units !== saved.units) body.units = draft.units;
  if (after.birth_date !== before.birth_date) body.birth_date = after.birth_date || null;
  if (after.sex !== before.sex) body.sex = after.sex || null;
  if (after.activity_level !== before.activity_level) {
    body.activity_level = after.activity_level || null;
  }
  if (after.calorie_aim !== before.calorie_aim) {
    const aim = aimValue(after.calorie_aim);
    if (aim === "invalid") return "invalid";
    body.calorie_aim = aim;
  }
  // The height is read in the saved units, the ones its fields show.
  const height = heightChange(after, before, saved.units);
  if (height === "invalid") return "invalid";
  if (height !== undefined) body.height = height;
  return body;
}

function ProfileForm({
  saved,
  save,
}: { saved: Profile; save: UseMutationResult<Profile, Error, ProfileChange> }) {
  const [draft, setDraft] = useState({
    time_zone: saved.time_zone,
    units: saved.units,
    calories: draftOf(saved),
  });
  const changes = changesOf(draft, saved);
  const changed = changes === "invalid" || Object.keys(changes).length > 0;

  return (
    <form
      className="space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        if (changes !== "invalid") save.mutate(changes);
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

      <CalorieInputs
        draft={draft.calories}
        setDraft={(calories) => setDraft({ ...draft, calories })}
        units={saved.units}
        today={todayIn(saved.time_zone)}
      />

      {changes === "invalid" && (
        <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
          Check the height and the calorie aim: the aim is a whole number from −2,000 to 2,000.
        </p>
      )}

      {save.isError && (
        <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
          {save.error instanceof ApiError && save.error.status === 422
            ? refusal(save.error)
            : "That didn't reach Koach. Your choices are still here."}
        </p>
      )}
      {save.isSuccess && !changed && (
        <output className="block text-sm text-pine-strong">Saved.</output>
      )}
      <div className="flex justify-end">
        <button
          type="submit"
          disabled={!changed || changes === "invalid" || save.isPending}
          className="inline-flex min-h-11 items-center justify-center rounded-2xl bg-pine px-5 text-sm font-semibold text-white transition-[background-color,transform] hover:bg-pine-strong active:scale-[0.98] disabled:opacity-50"
        >
          {save.isPending ? "Saving…" : save.isError ? "Save again" : "Save"}
        </button>
      </div>
    </form>
  );
}

function refusal(error: ApiError): string {
  // Request validation names a field "body.height.value"; the service, "birth_date".
  const fields = new Set(error.details.map((d) => d.field?.replace(/^body\./, "").split(".")[0]));
  if (fields.has("time_zone")) return "Koach doesn't know that time zone. Choose another.";
  if (fields.has("birth_date")) return "A birth date is before today.";
  if (fields.has("height")) return "A height is above 0 and below 300 cm (9 ft 10 in).";
  return "Koach couldn't save that. Check what you changed.";
}
