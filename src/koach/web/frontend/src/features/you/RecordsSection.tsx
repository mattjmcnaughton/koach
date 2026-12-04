import { usualMealsQuery } from "@/features/food/food";
import { type Units, bodyWeightsQuery, formatValue, todayIn } from "@/features/log/measurements";
import { useRules } from "@/features/progression/rules";
import { shortDate } from "@/features/season/format";
import { apiFetch } from "@/lib/api";
import { card } from "@/ui";
import { useQuery } from "@tanstack/react-query";
import { LinkRow, summaryOf } from "./LinkRow";
import { processors } from "./ProcessorsSection";
import { remindersSummary, useReminders } from "./reminders";

const count = (n: number, one: string, many: string) =>
  n === 0 ? "None yet" : `${n} ${n === 1 ? one : many}`;

/**
 * You's ruled list of what the person keeps (audit 18): each row shows where it
 * stands and opens its own screen.
 */
export function RecordsSection() {
  const reminders = useReminders();
  const usual = useQuery(usualMealsQuery);
  const rules = useRules();
  const byActivity = (rules.data?.rules ?? []).filter((r) => r.scope.kind === "activity_type");
  return (
    <section aria-labelledby="keeps-title" className={`${card} p-2`}>
      <h2 id="keeps-title" className="sr-only">
        What you keep
      </h2>
      <div className="divide-y divide-line">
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
          to="/you/reminders"
          title="Reminders"
          summary={summaryOf(reminders, () => remindersSummary(reminders.data ?? {}))}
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
