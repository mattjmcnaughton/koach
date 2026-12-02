import type { components } from "@/lib/api.gen";

// The forecast on screen (T78): a line on Today, the planned hour on a run's
// card, and an icon with the high and low on each Week day. Every phrase reads
// only what the forecast holds; a day or value it left out shows nothing, never
// a guess (constitution 1.1).

export type Forecast = components["schemas"]["ForecastOut"];
export type Day = Forecast["days"][number];
export type Hour = Day["hours"][number];

/** A chance of rain at or above this reads as rain. */
const RAINY = 50;

export type Sky = "clear" | "partly" | "cloud" | "fog" | "rain" | "snow" | "storm";

/** Which icon a WMO summary ("Light rain", "Mainly clear") draws; null when none. */
export function skyOf(summary: string | null): Sky | null {
  if (!summary) return null;
  const s = summary.toLowerCase();
  if (s.includes("thunder")) return "storm";
  if (s.includes("snow")) return "snow";
  if (s.includes("rain") || s.includes("drizzle") || s.includes("shower")) return "rain";
  if (s.includes("fog")) return "fog";
  if (s.includes("partly")) return "partly";
  if (s.includes("clear")) return "clear";
  return "cloud";
}

/** The icon for weather that is wet: snow or a storm keeps its own, anything drier is rain. */
function wetSky(summary: string | null): Sky {
  const sky = skyOf(summary);
  return sky === "snow" || sky === "storm" ? sky : "rain";
}

/** 12.6 reads "13°"; the unit's letter is left to the profile's units. */
export const degrees = (value: number) => `${Math.round(value)}°`;

/** "16:00" reads "4 pm", "00:00" reads "12 am". */
export function clockHour(time: string): string {
  const hour = Number(time.slice(0, 2));
  return `${hour % 12 || 12} ${hour < 12 ? "am" : "pm"}`;
}

/**
 * "13° / 4°" (or "13°/4°" with `sep` "/"); with one of them left out, which
 * one it is: "High 13°" or "Low 4°". Null when the forecast holds neither.
 */
export function highLow(day: Day, sep = " / "): string | null {
  if (day.high != null && day.low != null) return `${degrees(day.high)}${sep}${degrees(day.low)}`;
  if (day.high != null) return `High ${degrees(day.high)}`;
  if (day.low != null) return `Low ${degrees(day.low)}`;
  return null;
}

/** A forecast phrase, the icon it draws, and whether rain is likely. */
export type Shown = { text: string; sky: Sky; wet: boolean };

const isWet = (chance: number | null) => chance != null && chance >= RAINY;

/**
 * Today's line, from the hour `nowHour` on: "13° / 4° · Rain from 4 pm".
 * Rain is the first hour from now with a chance of 50% or more; without
 * hours, the day's chance; otherwise the day's summary. Its icon follows the
 * rain it names. Null when the day holds nothing.
 */
export function todayLine(day: Day, nowHour: number): Shown | null {
  const ahead = day.hours.filter((h) => Number(h.time.slice(0, 2)) >= nowHour);
  const wet = ahead.find((h) => isWet(h.rain_chance));
  let rain: string | null = null;
  if (wet) {
    rain =
      Number(wet.time.slice(0, 2)) === nowHour ? "Rain now" : `Rain from ${clockHour(wet.time)}`;
  } else if (day.hours.length === 0 && isWet(day.rain_chance)) {
    rain = `${day.rain_chance}% chance of rain`;
  }
  const parts = [highLow(day), rain ?? day.summary].filter(Boolean);
  if (!parts.length) return null;
  return {
    text: parts.join(" · "),
    sky: rain ? wetSky(wet?.summary ?? day.summary) : (skyOf(day.summary) ?? "cloud"),
    wet: rain !== null,
  };
}

/**
 * A run card's forecast: at its planned hour ("At 5 pm: 9° · 80% rain ·
 * Light rain"), or the day's when it has no time or the hour isn't in the
 * forecast ("13° / 4° · 90% rain · Rain"). Null when nothing is known.
 */
export function runWeather(day: Day, localTime: string | null): Shown | null {
  const hour = localTime
    ? day.hours.find((h) => h.time.slice(0, 2) === localTime.slice(0, 2))
    : undefined;
  const [at, chance, summary, parts] = hour
    ? [
        `At ${clockHour(hour.time)}: `,
        hour.rain_chance,
        hour.summary,
        [hour.temperature != null ? degrees(hour.temperature) : null],
      ]
    : ["", day.rain_chance, day.summary, [highLow(day)]];
  const shown = [...parts, chance != null ? `${chance}% rain` : null, summary].filter(Boolean);
  if (!shown.length) return null;
  const wet = isWet(chance);
  return {
    text: `${at}${shown.join(" · ")}`,
    sky: wet ? wetSky(summary) : (skyOf(summary) ?? "cloud"),
    wet,
  };
}

/** A day's sentence for screen readers: "Light rain, high 13°, low 4°, 90% chance of rain". */
export function daySentence(day: Day): string {
  return [
    day.summary,
    day.high != null ? `high ${degrees(day.high)}` : null,
    day.low != null ? `low ${degrees(day.low)}` : null,
    day.rain_chance != null ? `${day.rain_chance}% chance of rain` : null,
  ]
    .filter(Boolean)
    .join(", ");
}
