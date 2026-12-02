import { describe, expect, it } from "vitest";
import { type Day, clockHour, highLow, runWeather, skyOf, todayLine } from "./forecast";

function day(fields: Partial<Day> = {}): Day {
  return {
    date: "2026-12-02",
    summary: "Partly cloudy",
    high: 12.6,
    low: 4.4,
    rain: 0,
    rain_chance: 10,
    wind: 10,
    gusts: 20,
    hours: [],
    ...fields,
  };
}
const hour = (time: string, rain_chance: number | null, temperature: number | null = 9) => ({
  time,
  rain_chance,
  temperature,
  summary: rain_chance != null && rain_chance >= 50 ? "Light rain" : "Overcast",
});

describe("todayLine (T78)", () => {
  const wet = day({
    summary: "Rain",
    rain_chance: 90,
    hours: [hour("09:00", 70), hour("15:00", 20), hour("16:00", 80), hour("17:00", 85)],
  });

  it("names the first wet hour from now, not one already past", () => {
    expect(todayLine(wet, 11)).toEqual({
      text: "13° / 4° · Rain from 4 pm",
      sky: "rain",
      wet: true,
    });
  });

  it("says rain now when the current hour is wet", () => {
    expect(todayLine(wet, 16)?.text).toBe("13° / 4° · Rain now");
  });

  it("falls back to the day's summary when no hour ahead is wet", () => {
    expect(todayLine(wet, 18)?.text).toBe("13° / 4° · Rain");
  });

  it("uses the day's chance only when the forecast holds no hours", () => {
    expect(todayLine(day({ rain_chance: 60 }), 8)?.text).toBe("13° / 4° · 60% chance of rain");
  });

  it("draws the rain it names, not the day's clear sky; a dry day keeps its sky", () => {
    const clearThenWet = day({ summary: "Clear", hours: [hour("10:00", 5), hour("16:00", 80)] });
    expect(todayLine(clearThenWet, 9)?.sky).toBe("rain");
    expect(todayLine(clearThenWet, 17)).toEqual({
      text: "13° / 4° · Clear",
      sky: "clear",
      wet: false,
    });
  });

  it("never guesses: a day with nothing reads null, one temperature names which it is", () => {
    expect(
      todayLine(day({ summary: null, high: null, low: null, rain_chance: null }), 8),
    ).toBeNull();
    expect(highLow(day({ low: null }))).toBe("High 13°");
    expect(highLow(day({ high: null }))).toBe("Low 4°");
  });
});

describe("runWeather (T78)", () => {
  const d = day({ summary: "Rain", rain_chance: 90, hours: [hour("17:00", 80, 8.6)] });

  it("reads the hour the planned time falls in", () => {
    expect(runWeather(d, "17:30:00")).toEqual({
      text: "At 5 pm: 9° · 80% rain · Light rain",
      sky: "rain",
      wet: true,
    });
  });

  it("reads the day when the hour isn't in the forecast, or there is no time", () => {
    expect(runWeather(d, "06:00:00")?.text).toBe("13° / 4° · 90% rain · Rain");
    expect(runWeather(day(), null)).toEqual({
      text: "13° / 4° · 10% rain · Partly cloudy",
      sky: "partly",
      wet: false,
    });
  });

  it("is null when the day holds nothing", () => {
    expect(
      runWeather(day({ summary: null, high: null, low: null, rain_chance: null }), null),
    ).toBeNull();
  });
});

describe("clockHour and skyOf", () => {
  it("reads midnight and noon on a 12-hour clock", () => {
    expect([clockHour("00:00"), clockHour("12:00"), clockHour("23:00")]).toEqual([
      "12 am",
      "12 pm",
      "11 pm",
    ]);
  });

  it("draws freezing drizzle as rain and thunder with hail as a storm", () => {
    expect(skyOf("Light freezing drizzle")).toBe("rain");
    expect(skyOf("Thunderstorm with hail")).toBe("storm");
    expect(skyOf("Snow showers")).toBe("snow");
    expect(skyOf("Mainly clear")).toBe("clear");
    expect(skyOf(null)).toBeNull();
  });
});
