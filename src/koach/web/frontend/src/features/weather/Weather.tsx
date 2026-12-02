import { hourIn } from "@/features/today/today";
import { ApiError, apiFetch } from "@/lib/api";
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import {
  type Day,
  type Forecast,
  type Sky,
  daySentence,
  highLow,
  runWeather,
  skyOf,
  todayLine,
} from "./forecast";

export type ForecastState =
  | { kind: "loading" }
  | { kind: "no_home" }
  | { kind: "unavailable"; retry: () => void }
  | { kind: "ready"; forecast: Forecast; day: (date: string) => Day | undefined };

/**
 * The 7-day forecast at the home city, one read shared by Today and Week
 * (T78). Without a home city nothing is asked for. Keyed on the place, units
 * and zone, so changing any of them reads again.
 */
export function useForecast(): ForecastState {
  // The screen already reads the profile: this shares it without reading it
  // again on mount, and still follows a save or an invalidation.
  const profile = useQuery({
    queryKey: ["profile"],
    queryFn: () => apiFetch("/api/profile"),
    staleTime: Number.POSITIVE_INFINITY,
  });
  const p = profile.data;
  const forecast = useQuery({
    queryKey: ["weather", p?.home_place?.id, p?.units, p?.time_zone],
    queryFn: () => apiFetch("/api/weather"),
    enabled: !!p?.home_place,
    retry: false,
    staleTime: 30 * 60_000,
  });
  if (!p) return { kind: "loading" };
  const noHome =
    forecast.error instanceof ApiError && forecast.error.code === "home_location_needed";
  if (!p.home_place || noHome) return { kind: "no_home" };
  if (forecast.isError) return { kind: "unavailable", retry: () => forecast.refetch() };
  if (!forecast.data) return { kind: "loading" };
  const days = new Map(forecast.data.days.map((d) => [d.date, d]));
  return { kind: "ready", forecast: forecast.data, day: (date) => days.get(date) };
}

/** Today's one line under the date: "☂ 13° / 4° · Rain from 4 pm", with Open-Meteo's credit. */
export function TodayForecast({ today, zone }: { today: string; zone: string }) {
  const state = useForecast();
  if (state.kind === "loading") return null;
  const box = "flex min-h-11 flex-wrap items-center gap-x-2 text-sm";
  if (state.kind === "no_home") {
    return (
      <section aria-label="Forecast" className={`${box} text-muted`}>
        <WeatherIcon sky="cloud" className="text-faint" />
        <Link
          to="/you"
          className="inline-flex min-h-11 items-center font-semibold text-pine-strong underline underline-offset-2"
        >
          Set your home city for the forecast
        </Link>
      </section>
    );
  }
  if (state.kind === "unavailable") {
    return (
      <section aria-label="Forecast" className={`${box} text-muted`}>
        <span>Forecast not available right now.</span>
        <button
          type="button"
          onClick={state.retry}
          className="inline-flex min-h-11 items-center font-semibold text-pine-strong underline underline-offset-2"
        >
          Try again
        </button>
      </section>
    );
  }
  const day = state.day(today);
  // Read on each render, so a refetch or a return to the tab moves it on.
  const line = day ? todayLine(day, hourIn(zone)) : null;
  return (
    <section aria-label="Forecast" className={box}>
      {line ? (
        <>
          <WeatherIcon sky={line.sky} className="text-sky" />
          <span className="font-semibold tabular-nums">{line.text}</span>
        </>
      ) : (
        <span className="text-muted">No forecast for today yet.</span>
      )}
      <Credit forecast={state.forecast} className="-mt-3" />
    </section>
  );
}

/** Open-Meteo's credit, linked, wherever a forecast shows (CC BY 4.0, ADR 0013). */
export function Credit({ forecast, className = "" }: { forecast: Forecast; className?: string }) {
  return (
    <a
      href={forecast.attribution.url}
      target="_blank"
      rel="noreferrer"
      className={`inline-flex min-h-11 items-center text-2xs text-faint underline underline-offset-2 ${className}`}
    >
      {forecast.attribution.text}
    </a>
  );
}

/** A run card's forecast at its planned hour, sky when rain is likely; nothing when unknown. */
export function RunForecast({ date, localTime }: { date: string; localTime: string | null }) {
  const state = useForecast();
  if (state.kind !== "ready") return null;
  const day = state.day(date);
  const weather = day ? runWeather(day, localTime) : null;
  if (!weather) return null;
  return (
    <section
      aria-label="Forecast for this run"
      className={`mt-2 flex items-center gap-2 rounded-2xl px-3 py-2 text-sm tabular-nums ${
        weather.wet ? "bg-sky-soft font-semibold text-sky" : "bg-cream text-muted"
      }`}
    >
      <WeatherIcon sky={weather.sky} />
      <span>{weather.text}</span>
    </section>
  );
}

/** A Week day's icon with its high and low; nothing for a day the forecast doesn't hold. */
export function DayForecast({ day }: { day: Day | undefined }) {
  const temps = day ? highLow(day, "/") : null;
  const sky = day ? skyOf(day.summary) : null;
  if (!day || (!temps && !sky)) return null;
  return (
    <span className="flex shrink-0 items-center gap-1 text-xs text-muted tabular-nums">
      {sky && <WeatherIcon sky={sky} className={sky === "rain" ? "text-sky" : ""} />}
      <span aria-hidden="true">{temps}</span>
      <span className="sr-only">Forecast: {daySentence(day)}</span>
    </span>
  );
}

/** A 16-point line icon in the text's colour. */
export function WeatherIcon({ sky, className = "" }: { sky: Sky; className?: string }) {
  const cloud = "M7 18h10a4 4 0 0 0 .5-7.97A6 6 0 0 0 6.1 11.2 3.5 3.5 0 0 0 7 18Z";
  // The same cloud, raised, with something falling from it.
  const high = <path d="M7 14h10a4 4 0 0 0 .5-7.97A6 6 0 0 0 6.1 7.2 3.5 3.5 0 0 0 7 14Z" />;
  return (
    <svg
      viewBox="0 0 24 24"
      aria-hidden="true"
      data-sky={sky}
      className={`size-4 shrink-0 ${className}`}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {sky === "clear" ? (
        <>
          <circle cx="12" cy="12" r="4" />
          <path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
        </>
      ) : sky === "partly" ? (
        <>
          <path d="M8 3v1.5M3 8h1.5M4.5 4.5l1 1M11.5 4.5l-1 1" />
          <path d="M5.3 10.2A3.5 3.5 0 0 1 11 6" />
          <path d="M9 19h8a3.5 3.5 0 0 0 .4-6.97A5 5 0 0 0 8 12.8 3 3 0 0 0 9 19Z" />
        </>
      ) : sky === "rain" ? (
        <>
          {high}
          <path d="M8 17l-1 3M12 17l-1 3M16 17l-1 3" />
        </>
      ) : sky === "snow" ? (
        <>
          {high}
          <path d="M8 18h.01M12 20h.01M16 18h.01" strokeWidth="2.6" />
        </>
      ) : sky === "storm" ? (
        <>
          {high}
          <path d="M12.5 15l-2 3.5h3l-2 3.5" />
        </>
      ) : sky === "fog" ? (
        <path d="M4 9h16M6 13h12M4 17h16" />
      ) : (
        <path d={cloud} />
      )}
    </svg>
  );
}
