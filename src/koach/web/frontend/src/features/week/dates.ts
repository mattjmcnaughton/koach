// Calendar dates as YYYY-MM-DD strings. A week runs Monday to Sunday (NFR-5),
// and "today" is the profile's date (constitution 6.1), so these never read the
// device's clock or time zone: the arithmetic is on the date alone, in UTC.

function toUTC(iso: string): Date {
  return new Date(`${iso}T00:00:00Z`);
}

function fromUTC(date: Date): string {
  return date.toISOString().slice(0, 10);
}

export function addDays(iso: string, days: number): string {
  const date = toUTC(iso);
  date.setUTCDate(date.getUTCDate() + days);
  return fromUTC(date);
}

/** The Monday of the week holding `iso`. */
export function weekStart(iso: string): string {
  return addDays(iso, -((toUTC(iso).getUTCDay() + 6) % 7));
}

/** Monday to Sunday of the week starting `start`. */
export function weekDays(start: string): string[] {
  return Array.from({ length: 7 }, (_, i) => addDays(start, i));
}

const day = (iso: string, options: Intl.DateTimeFormatOptions) =>
  toUTC(iso).toLocaleDateString("en-US", { timeZone: "UTC", ...options });

/** "Mon", "Tue", … */
export const weekdayShort = (iso: string) => day(iso, { weekday: "short" });

/** "Monday", "Tuesday", … */
export const weekdayLong = (iso: string) => day(iso, { weekday: "long" });

/** "Nov 23" */
export const shortDate = (iso: string) => day(iso, { month: "short", day: "numeric" });

/** "Monday, Nov 23" */
export const longDate = (iso: string) =>
  day(iso, { weekday: "long", month: "short", day: "numeric" });

/** "Nov 23 – 29", or "Nov 30 – Dec 6" across a month. */
export function weekLabel(start: string): string {
  const end = addDays(start, 6);
  const sameMonth = start.slice(0, 7) === end.slice(0, 7);
  return `${shortDate(start)} – ${sameMonth ? Number(end.slice(8)) : shortDate(end)}`;
}
