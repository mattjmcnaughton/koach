import { usualMealsQuery } from "@/features/food/food";
import { type Units, bodyWeightsQuery, formatValue, todayIn } from "@/features/log/measurements";
import { useWeeklyOffDays, weeklySummary } from "@/features/off-days/offDays";
import { useRules } from "@/features/progression/rules";
import { reportsQuery } from "@/features/report/ReportButton";
import { shortDate } from "@/features/season/format";
import { apiFetch } from "@/lib/api";
import { card } from "@/ui";
import { useQuery } from "@tanstack/react-query";
import { LinkRow, summaryOf } from "./LinkRow";
import { processors } from "./ProcessorsSection";
import { calorieTargetKey } from "./calories/CalorieSection";
import { kcal } from "./calories/calories";
import { remindersSummary, useReminders } from "./reminders";

const count = (n: number, one: string, many: string) =>
  n === 0 ? "None yet" : `${n} ${n === 1 ? one : many}`;

/**
 * You's ruled list of the person's settings and what they keep (audit 18): each
 * row shows where it stands, in the profile's units, and opens its own screen.
 */
export function RecordsSection() {
  const reminders = useReminders();
  const weekly = useWeeklyOffDays();
  const usual = useQuery(usualMealsQuery);
  const rules = useRules();
  const reports = useQuery(reportsQuery);
  const byActivity = (rules.data?.rules ?? []).filter((r) => r.scope.kind === "activity_type");
  return (
    <section aria-labelledby="keeps-title" className={`${card} p-2`}>
      <h2 id="keeps-title" className="sr-only">
        Settings
      </h2>
      <div className="divide-y divide-line">
        <ProfileRows />
        <BodyWeightRow />
        <LinkRow
          to="/you/usual-meals"
          title="Usual meals"
          summary={summaryOf(usual, () =>
            count(usual.data?.usual_meals.length ?? 0, "meal", "meals"),
          )}
        />
        <LinkRow
          to="/you/progression-rules"
          title="Progression rules"
          summary={summaryOf(rules, () => count(byActivity.length, "rule", "rules"))}
        />
        <LinkRow
          to="/you/off-days"
          title="Off days"
          summary={summaryOf(weekly, () => weeklySummary(weekly.data?.weekdays ?? []))}
        />
        <LinkRow
          to="/you/reminders"
          title="Reminders"
          summary={summaryOf(reminders, () => remindersSummary(reminders.data ?? {}))}
        />
        <LinkRow
          to="/you/reports"
          title="Reports"
          summary={summaryOf(reports, () =>
            count(reports.data?.reports.length ?? 0, "report", "reports"),
          )}
        />
        <LinkRow
          to="/you/data"
          title="Where your data goes"
          summary={`Only to ${processors.length} named services`}
        />
      </div>
    </section>
  );
}

/** Profile and Calories share one screen, since one Save keeps both. */
function ProfileRows() {
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => apiFetch("/api/profile") });
  const target = useQuery({
    queryKey: calorieTargetKey,
    queryFn: () => apiFetch("/api/calorie-target"),
  });
  return (
    <>
      <LinkRow
        to="/you/profile"
        title="Profile"
        summary={summaryOf(profile, () => {
          const data = profile.data;
          if (!data) return "";
          const units = data.units === "us" ? "US units" : "Metric";
          return `${data.home_place?.name ?? data.time_zone.replace(/_/g, " ")} · ${units}`;
        })}
      />
      <LinkRow
        to="/you/profile"
        hash="calories"
        title="Calories"
        summary={summaryOf(target, () => {
          const found = target.data;
          if (found?.target_kcal != null) return `Target ${kcal(found.target_kcal)} kcal a day`;
          if (found?.maintenance_kcal != null) {
            return `Maintenance ${kcal(found.maintenance_kcal)} kcal a day`;
          }
          return "Needs your profile";
        })}
      />
    </>
  );
}

function BodyWeightRow() {
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => apiFetch("/api/profile") });
  if (!profile.data) {
    return (
      <LinkRow to="/you/body-weight" title="Body weight" summary={summaryOf(profile, () => "")} />
    );
  }
  return <LatestWeight today={todayIn(profile.data.time_zone)} units={profile.data.units} />;
}

function LatestWeight({ today, units }: { today: string; units: Units }) {
  const entries = useQuery(bodyWeightsQuery(today));
  const latest = entries.data?.[0];
  return (
    <LinkRow
      to="/you/body-weight"
      title="Body weight"
      summary={summaryOf(entries, () =>
        latest
          ? `${formatValue(latest, units)} · ${
              latest.local_date === today ? "Today" : shortDate(latest.local_date)
            }`
          : "None in the last year",
      )}
    />
  );
}
