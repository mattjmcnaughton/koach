import { type Browser, type Page, expect, test } from "@playwright/test";
import { signInAs } from "./keycloak";

// The forecast on screen (T78), against the fake Open-Meteo in
// tests/e2e/fake_open_meteo.py: today turns wet two hours from now (11 pm at
// the latest), the third day rains all day, and Stormfront's forecast always
// fails. Synthetic data only; no test reaches Open-Meteo.

const zone = "America/New_York";

async function newPage(browser: Browser) {
  return browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: zone,
    locale: "en-US",
  });
}

async function freshUser(browser: Browser): Promise<Page> {
  const user = `weather-${test.info().project.name}`;
  const first = await newPage(browser);
  await signInAs(first, user);
  await expect(first).toHaveURL(/\/today$/);
  await api(first, "post", "/api/delete-all-my-data", {});
  await first.close();
  const page = await newPage(browser);
  await signInAs(page, user);
  await expect(page).toHaveURL(/\/today$/);
  await api(page, "patch", "/api/profile", { time_zone: zone, units: "us" });
  return page;
}

async function api(page: Page, method: "post" | "patch", path: string, data: object) {
  const origin = new URL(page.url()).origin;
  const response = await page.request[method](path, { data, headers: { Origin: origin } });
  expect(response.ok(), await response.text()).toBe(true);
  return response.status() === 204 ? null : response.json().catch(() => null);
}

async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-${name}.png`),
    animations: "disabled",
  });
}

const todayIn = () =>
  new Intl.DateTimeFormat("en-CA", { timeZone: zone, dateStyle: "short" }).format(new Date());

test("The forecast on Today, on a run card and on Week, and when it can't be had", async ({
  browser,
}) => {
  const page = await freshUser(browser);
  const asked: string[] = [];
  page.on("request", (r) => {
    if (new URL(r.url()).pathname === "/api/weather") asked.push(r.url());
  });
  const today = todayIn();
  // A run at 11 pm, when the fake's today is always wet.
  await api(page, "post", "/api/planned-workouts", {
    id: crypto.randomUUID(),
    local_date: today,
    local_time: "23:00:00",
    name: "Easy 5K",
    activity_type: "run",
  });

  // No home city: one way to set it, nothing guessed, no forecast read.
  await page.goto("/today");
  const line = page.getByLabel("Forecast", { exact: true });
  await expect(line).toHaveText("Set your home city for the forecast");
  const run = page.getByRole("article", { name: "Easy 5K" });
  await expect(run).toBeVisible();
  await expect(run.getByLabel("Forecast for this run")).toHaveCount(0);
  await shot(page, "today-no-home");
  await page.goto("/week");
  await expect(page.getByText(/^Forecast:/)).toHaveCount(0);
  expect(asked).toEqual([]);

  // Brooklyn: the line, the run's hour in sky, and each day on Week.
  await api(page, "patch", "/api/profile", { home_place: { id: 5110302, name: "Brooklyn" } });
  await page.goto("/today");
  await expect(line).toContainText(/^\d+° \/ \d+° · Rain (from \d+ (am|pm)|now)/);
  await expect(line.getByRole("link", { name: "Weather data by Open-Meteo.com" })).toHaveAttribute(
    "href",
    "https://open-meteo.com/",
  );
  const forecast = run.getByLabel("Forecast for this run");
  await expect(forecast).toHaveText(/^At 11 pm: \d+° · 80% rain · Light rain$/);
  await expect(forecast).toHaveClass(/bg-sky-soft/);
  await shot(page, "today-forecast");
  await page.goto("/week");
  const days = page.getByRole("region", { name: /^Days,/ });
  await expect(days.getByText(/^Forecast: /).first()).toBeAttached();
  await expect(page.getByRole("link", { name: "Weather data by Open-Meteo.com" })).toBeVisible();
  await shot(page, "week-forecast");

  // A provider that fails: named, with Try again, and no run forecast guessed.
  await api(page, "patch", "/api/profile", {
    home_place: { id: 9000001, name: "Stormfront" },
  });
  await page.goto("/today");
  await expect(line).toContainText("Forecast not available right now.");
  await expect(line.getByRole("button", { name: "Try again" })).toBeVisible();
  await expect(run.getByLabel("Forecast for this run")).toHaveCount(0);
  await shot(page, "today-unavailable");
  await page.goto("/week");
  await expect(page.getByRole("region", { name: /^Days,/ })).toBeVisible();
  await expect(page.getByText(/^Forecast: /)).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Weather data by Open-Meteo.com" })).toHaveCount(0);
});
