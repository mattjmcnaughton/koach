import { LinkRow, summaryOf } from "./LinkRow";
import { remindersSummary, useReminders } from "./reminders";

/** You's row for reminders; the screen itself is /you/reminders (T79). */
export function RemindersSection() {
  const reminders = useReminders();
  return (
    <section aria-label="Reminders" className="rounded-3xl bg-card p-2 shadow-soft">
      <LinkRow
        to="/you/reminders"
        title="Reminders"
        summary={summaryOf(reminders, () => remindersSummary(reminders.data ?? {}))}
      />
    </section>
  );
}
