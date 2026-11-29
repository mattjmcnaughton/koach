import { FoodQuickAdd } from "@/features/food/FoodQuickAdd";
import { TodayLog } from "@/features/log/TodayLog";
import { todayIn } from "@/features/log/measurements";
import { TrainingQuickAdd } from "@/features/training/TrainingQuickAdd";
import { apiFetch } from "@/lib/api";
import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";

export const Route = createFileRoute("/today")({
  component: Today,
});

function Today() {
  // Today is the profile's date, not the device's (constitution 6.1).
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => apiFetch("/api/profile") });
  const date = profile.data ? todayIn(profile.data.time_zone) : null;
  return (
    <div className="space-y-4">
      <header className="pt-2">
        <h1 className="font-display text-3xl font-semibold">Today</h1>
        {date && (
          <p className="text-sm text-muted">
            {new Date(`${date}T12:00:00`).toLocaleDateString("en-US", {
              weekday: "long",
              month: "long",
              day: "numeric",
            })}
          </p>
        )}
      </header>
      {profile.data && date ? (
        <>
          <FoodQuickAdd date={date} units={profile.data.units} />
          <TrainingQuickAdd date={date} units={profile.data.units} />
          <TodayLog date={date} units={profile.data.units} />
        </>
      ) : profile.isError ? (
        <section role="alert" className="rounded-3xl bg-danger-soft p-4 text-sm text-danger">
          <p>Koach couldn't load today.</p>
          <button
            type="button"
            onClick={() => profile.refetch()}
            className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
          >
            Load again
          </button>
        </section>
      ) : (
        <p className="text-sm text-muted">Loading today…</p>
      )}
    </div>
  );
}
