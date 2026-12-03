import { type Browser, type Page, expect, test } from "@playwright/test";
import { signInAs } from "./keycloak";

// Training maxes and percentage loads (T47, TRN-7, TRN-7a), from data recorded
// through the API, with synthetic data only. Dates are relative to today in the
// profile's zone, so any day works.

const zone = "America/New_York";
const DAY = 86_400_000;
const today = new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(new Date());
const plus = (iso: string, days: number) =>
  new Date(Date.parse(`${iso}T00:00:00Z`) + days * DAY).toISOString().slice(0, 10);
const long = (iso: string) =>
  new Date(`${iso}T12:00:00Z`).toLocaleDateString("en-US", {
    timeZone: "UTC",
    weekday: "long",
    month: "short",
    day: "numeric",
  });

async function newPage(browser: Browser) {
  return browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: zone,
    locale: "en-US",
  });
}

// Each run starts its synthetic User from nothing, as plans.spec.ts does.
async function freshUser(browser: Browser): Promise<Page> {
  const user = `maxes-${test.info().project.name}`;
  const first = await newPage(browser);
  await signInAs(first, user);
  await expect(first).toHaveURL(/\/today$/);
  const erased = await first.request.post("/api/delete-all-my-data", {
    headers: { Origin: new URL(first.url()).origin },
  });
  expect(erased.ok()).toBe(true);
  await first.close();
  const page = await newPage(browser);
  await signInAs(page, user);
  await expect(page).toHaveURL(/\/today$/);
  return page;
}

async function api(page: Page, method: "post" | "patch" | "put", path: string, data: object) {
  const origin = new URL(page.url()).origin;
  const response = await page.request[method](path, { data, headers: { Origin: origin } });
  expect(response.ok(), await response.text()).toBe(true);
  return response.json();
}

async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-${name}.png`),
    animations: "disabled",
  });
}

test("The library sets a training max; planned workouts read it, the 1RM, or nothing", async ({
  browser,
}) => {
  const page = await freshUser(browser);
  await api(page, "patch", "/api/profile", { time_zone: zone, units: "us" });
  const found = await page.request.get("/api/exercises");
  const library = new Map<string, string>(
    (await found.json()).exercises.map((e: { name: string; id: string }) => [e.name, e.id]),
  );
  // Bench: a recent 225 lb × 3 gives an estimated 1RM of 247.5 lb.
  await api(page, "post", "/api/training-sessions", {
    id: crypto.randomUUID(),
    local_date: plus(today, -3),
    activity_type: "strength",
    sets: [
      { exercise_id: library.get("Bench press"), reps: 3, load: { value: "225", unit: "lb" } },
    ],
  });
  const planned = (date: string, name: string, exercise: string, percent: string) =>
    api(page, "post", "/api/planned-workouts", {
      id: crypto.randomUUID(),
      local_date: date,
      name,
      activity_type: "strength",
      exercises: [
        {
          exercise_id: library.get(exercise),
          sets: [1, 2, 3].map(() => ({ reps_min: 5, reps_max: 5, load_percent: percent })),
        },
      ],
    });
  // All on today, so Week always shows them; today reads the window before it.
  await planned(today, "Squat day", "Back squat", "75");
  await planned(today, "Bench day", "Bench press", "80");
  await planned(today, "Pull day", "Barbell row", "75");

  // The person sets their squat training max in the library, on Week's
  // Training setup: 215 lb from today.
  await page.getByRole("link", { name: "Week" }).first().click();
  await page
    .getByRole("region", { name: "Training setup" })
    .getByRole("button", {
      name: "Exercise library",
    })
    .click();
  const sheet = page.getByRole("dialog", { name: "Exercise library" });
  await sheet.getByRole("button", { name: /^Back squat/ }).click();
  const maxes = sheet.getByRole("region", { name: "Training max for Back squat" });
  await expect(maxes.getByText("None set: percentages read your estimated 1RM.")).toBeVisible();
  await maxes.getByLabel("Load in lb").fill("215");
  await maxes.getByRole("button", { name: "Set" }).click();
  await expect(maxes.getByRole("listitem")).toContainText("215 lb");
  await expect(maxes.getByLabel("Load in lb")).toHaveValue("");
  await maxes.scrollIntoViewIfNeeded();
  await shot(page, "training-max-library");
  // A time exercise has no training max section.
  await sheet.getByRole("button", { name: /^Plank/ }).click();
  await expect(sheet.getByRole("region", { name: "Training max for Plank" })).toHaveCount(0);
  await sheet.getByRole("button", { name: "Done" }).click();
  await expect(sheet).toBeHidden();

  // Week reads each basis, and unknown, with the load rounded for display.
  await page.getByRole("link", { name: "Week" }).first().click();
  const days = page.getByRole("region", { name: /^Days, / });
  const row = (title: string, date: string) =>
    days.getByRole("button", { name: `${title}, ${long(date)}` });
  const wanted: [string, string][] = [
    ["Squat day", "75% of training max 215 lb ≈ 160 lb"],
    ["Bench day", "80% of 1RM 247.5 lb ≈ 200 lb"],
    ["Pull day", "75% of 1RM, no recent sets"],
  ];
  for (const [title, line] of wanted) await expect(row(title, today)).toContainText(line);
  await shot(page, "training-max-week");
  // Each reading in full on its plan item sheet.
  for (const [title, line] of wanted) {
    await row(title, today).click();
    const item = page.getByRole("dialog", { name: title });
    await expect(item).toContainText(line);
    await shot(page, `training-max-${title.toLowerCase().replace(" ", "-")}`);
    await item.getByRole("button", { name: "Close" }).click();
    await expect(item).toBeHidden();
  }
  await page.close();
});
