import { type Browser, type Page, expect, test } from "@playwright/test";
import { signInAs } from "./keycloak";

// Plan items and planned rest on Week and Earlier (T15, PLAN-1 to PLAN-7,
// PLAN-11), from plans recorded through the API, with synthetic data only.
// Dates are relative to today in the profile's zone, so any day works.

const zone = "America/New_York";
const DAY = 86_400_000;

const today = new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(new Date());
const plus = (iso: string, days: number) =>
  new Date(Date.parse(`${iso}T00:00:00Z`) + days * DAY).toISOString().slice(0, 10);
const monday = plus(today, -((new Date(`${today}T00:00:00Z`).getUTCDay() + 6) % 7));
const long = (iso: string) =>
  new Date(`${iso}T12:00:00Z`).toLocaleDateString("en-US", {
    timeZone: "UTC",
    weekday: "long",
    month: "short",
    day: "numeric",
  });
const short = (iso: string) =>
  new Date(`${iso}T12:00:00Z`).toLocaleDateString("en-US", {
    timeZone: "UTC",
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

// Each run starts its synthetic User from nothing, as week.spec.ts does.
async function freshUser(browser: Browser): Promise<Page> {
  const user = `plans-${test.info().project.name}`;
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

async function seed(page: Page) {
  await api(page, "patch", "/api/profile", { time_zone: zone, units: "us" });
  const found = await page.request.get("/api/exercises");
  const library = new Map<string, string>(
    (await found.json()).exercises.map((e: { name: string; id: string }) => [e.name, e.id]),
  );
  const fives = (name: string, lb: string) => ({
    exercise_id: library.get(name),
    sets: [1, 2, 3].map(() => ({ reps_min: 5, reps_max: 5, load: { value: lb, unit: "lb" } })),
  });
  const template = await api(page, "post", "/api/templates", {
    id: crypto.randomUUID(),
    name: "Strength A",
    activity_type: "strength",
    exercises: [fives("Back squat", "185"), fives("Bench press", "135")],
  });
  const planned = (date: string, body: object = { template_id: template.id }) =>
    api(page, "post", "/api/planned-workouts", {
      id: crypto.randomUUID(),
      local_date: date,
      ...body,
    });
  const rest = (date: string) =>
    api(page, "post", "/api/planned-rest", { id: crypto.randomUUID(), local_date: date });
  const outcome = (id: string, body: object) =>
    api(page, "put", `/api/plan-items/${id}/outcome`, body);
  const session = (date: string, body: object) =>
    api(page, "post", "/api/training-sessions", {
      id: crypto.randomUUID(),
      local_date: date,
      ...body,
    });

  // The three days before today: skipped, done in one tap, and rest done.
  const skipped = await planned(plus(today, -3));
  await outcome(skipped.id, { outcome: "skipped", reason: "Travelling" });
  const done = await planned(plus(today, -2));
  await session(plus(today, -2), { activity_type: "strength", fulfils: done.id });
  await outcome((await rest(plus(today, -1))).id, { outcome: "done" });
  // Today: Strength A not recorded yet, and planned rest beside it with a run
  // logged, so Koach offers to mark the rest replaced (PLAN-7, PLAN-11).
  await planned(today);
  await rest(today);
  await session(today, {
    activity_type: "run",
    local_time: "07:10",
    distance: { value: "3.1", unit: "mi" },
    duration_seconds: 1680,
  });
  // To come: a ride and a rest day.
  await planned(plus(today, 1), { name: "Long ride", activity_type: "ride" });
  await rest(plus(today, 2));
  // Last week: one done on another date than planned (PLAN-6).
  const moved = await planned(plus(monday, -6));
  await session(plus(monday, -5), { activity_type: "strength", fulfils: moved.id });
}

test("Week shows plan items and planned rest; Done, rest replaced, planning, Earlier's Plans", async ({
  browser,
}) => {
  const page = await freshUser(browser);
  await seed(page);
  await page.getByRole("link", { name: "Week" }).first().click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Week");
  const days = page.getByRole("region", { name: /^Days, / });
  const planned = (date: string) => days.getByRole("list", { name: `Planned, ${long(date)}` });
  const row = (title: string, date: string) =>
    days.getByRole("button", { name: `${title}, ${long(date)}` });
  const onThisWeek = (date: string) => date >= monday;

  // Each state reads differently: an outcome is a filled pill, unrecorded a
  // dashed one, and planned rest is its own sky row.
  if (onThisWeek(plus(today, -3))) {
    await expect(row("Strength A", plus(today, -3))).toContainText("Travelling");
    await expect(row("Strength A", plus(today, -3))).toContainText("Skipped");
  }
  if (onThisWeek(plus(today, -2))) {
    await expect(row("Strength A", plus(today, -2))).toContainText("Done");
  }
  if (onThisWeek(plus(today, -1))) {
    await expect(row("Rest day", plus(today, -1))).toContainText("Recovery is part of the plan");
  }
  await expect(row("Strength A", today)).toContainText("Not recorded");
  await expect(row("Strength A", today)).toContainText("2 exercises · Back squat 3×5 @ 185 lb");
  await expect(row("Rest day", today)).toContainText("Not recorded");
  await expect(planned(today).getByText("Planned rest: mark as replaced?")).toBeVisible();
  // A day with plans is not open; the run shows beside them, unlinked.
  const todayRow = days.locator(":scope > ul > li").filter({
    has: page.getByRole("list", { name: `Planned, ${long(today)}` }),
  });
  await expect(todayRow.getByText("Open", { exact: true })).toHaveCount(0);
  await expect(todayRow.getByRole("button", { name: /^Run workout/ })).toBeVisible();
  await page.evaluate(() => window.scrollTo(0, 0));
  await shot(page, "week-plans");
  await todayRow.evaluate((li) => li.scrollIntoView({ block: "center" }));
  await shot(page, "week-today");

  // PLAN-11: one tap marks the rest replaced by the run, which then shows
  // through the rest row.
  await planned(today).getByRole("button", { name: "Mark replaced" }).click();
  await expect(row("Rest day", today)).toContainText("Replaced");
  await expect(row("Rest day", today)).toContainText("Instead: Run workout");
  await expect(todayRow.getByRole("button", { name: /^Run workout/ })).toHaveCount(0);

  // Done as planned records the plan's sets and offers Add details (T73).
  await row("Strength A", today).click();
  const sheet = page.getByRole("dialog", { name: "Strength A" });
  await expect(sheet.getByText(`Planned ${long(today)}`)).toBeVisible();
  await shot(page, "plan-sheet");
  await sheet.getByRole("button", { name: "Done as planned" }).click();
  await expect(sheet.getByRole("button", { name: "Add details" })).toBeVisible();
  await shot(page, "plan-done");
  // Changing it in the same sheet keeps the session Done made, in one tap.
  await sheet.getByRole("button", { name: "Partly", exact: true }).click();
  await expect(sheet.getByText("Partly done", { exact: true })).toBeVisible();
  await expect(sheet.getByRole("button", { name: "Save" })).toHaveCount(0);
  await sheet.getByRole("button", { name: "Add details" }).click();
  // The session sheet is titled with the workout's name, never "Edit workout".
  const details = page.getByRole("dialog", { name: "Strength A" });
  await expect(details).toBeVisible();
  await details.getByRole("button", { name: "Close" }).click();
  await expect(details).toBeHidden();
  await expect(row("Strength A", today)).toContainText("Partly done");
  await page.reload();
  await expect(row("Strength A", today)).toContainText("Partly done");

  // A day to come, next week's Wednesday: its "+" plans and rests, and logs
  // nothing yet. Next week also holds the ride planned for tomorrow, when
  // today is a Sunday.
  const future = plus(monday, 9);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.getByRole("button", { name: "Next week" }).click();
  if (plus(today, 1) >= plus(monday, 7)) {
    await expect(row("Long ride", plus(today, 1))).toContainText("Planned");
  }
  const futureDay = days
    .locator(":scope > ul > li")
    .filter({ has: page.getByRole("heading", { name: long(future) }) });
  await futureDay.getByRole("button", { name: `Add to ${long(future)}` }).click();
  await expect(futureDay.getByRole("button", { name: "Plan a workout" })).toBeVisible();
  await expect(futureDay.getByRole("button", { name: "Log a meal" })).toHaveCount(0);
  await page.evaluate(() => window.scrollTo(0, 0));
  await shot(page, "week-future-add");
  await futureDay.getByRole("button", { name: "Plan a workout" }).click();
  const planning = page.getByRole("dialog", { name: `Plan for ${long(future)}` });
  await expect(planning.getByRole("button", { name: /^Strength A/ })).toContainText(
    "Strength · 2 exercises · Back squat 3×5 @ 185 lb",
  );
  await shot(page, "plan-something");
  await planning.getByRole("button", { name: /^Strength A/ }).click();
  await expect(planning).toBeHidden();
  await expect(row("Strength A", future)).toContainText("Planned");
  // Plan a rest day, and Remove rest day while it is unrecorded.
  await futureDay.getByRole("button", { name: `Add to ${long(future)}` }).click();
  await futureDay.getByRole("button", { name: "Plan a rest day" }).click();
  await expect(row("Rest day", future)).toContainText("Planned");
  await page.evaluate(() => window.scrollTo(0, 0));
  await shot(page, "week-future");
  await futureDay.getByRole("button", { name: `Add to ${long(future)}` }).click();
  await futureDay.getByRole("button", { name: "Remove rest day" }).click();
  await expect(row("Rest day", future)).toHaveCount(0);

  // Earlier's Plans filter: last week's plan, done on another day.
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.getByRole("button", { name: "This week" }).click();
  await expect(page.getByText(/^This week · /)).toBeVisible();
  const earlier = page.getByRole("region", { name: "Earlier" });
  await page.evaluate(() =>
    document.getElementById("earlier-title")?.scrollIntoView({ block: "start" }),
  );
  await earlier
    .getByRole("group", { name: "Filter Earlier" })
    .getByRole("button", { name: "Plans" })
    .click();
  const lastWeek = earlier.getByRole("button", { name: `Strength A, ${long(plus(monday, -6))}` });
  await expect(lastWeek).toContainText(`Done ${short(plus(monday, -5))}`);
  await expect(earlier.getByRole("button", { name: /^Strength workout/ })).toHaveCount(0);
  await page.evaluate(() =>
    document.getElementById("earlier-title")?.scrollIntoView({ block: "start" }),
  );
  await shot(page, "earlier-plans");
  await page.close();
});

test("A session two planned workouts match is offered to each, and one tap marks it done", async ({
  browser,
}) => {
  // What an agent's `fulfils: "auto"` leaves when two plans match (D6).
  const page = await freshUser(browser);
  await api(page, "patch", "/api/profile", { time_zone: zone, units: "us" });
  const plan = (name: string) =>
    api(page, "post", "/api/planned-workouts", {
      id: crypto.randomUUID(),
      local_date: today,
      name,
      activity_type: "run",
    });
  await plan("Easy run");
  await plan("Tempo run");
  await api(page, "post", "/api/training-sessions", {
    id: crypto.randomUUID(),
    local_date: today,
    activity_type: "run",
    duration_seconds: 1800,
  });
  await page.getByRole("link", { name: "Week" }).first().click();
  const days = page.getByRole("region", { name: /^Days, / });
  const planned = days.getByRole("list", { name: `Planned, ${long(today)}` });
  await expect(planned.getByRole("button", { name: "Mark done" })).toHaveCount(2);
  await planned.evaluate((ul) => ul.scrollIntoView({ block: "center" }));
  await shot(page, "week-plan-choice");
  await planned.getByRole("button", { name: "Mark done" }).first().click();
  await expect(days.getByRole("button", { name: `Easy run, ${long(today)}` })).toContainText(
    "Done",
  );
  await expect(planned.getByRole("button", { name: "Mark done" })).toHaveCount(0);
  await expect(days.getByRole("button", { name: `Tempo run, ${long(today)}` })).toContainText(
    "Not recorded",
  );
  await page.close();
});

test("Today shows its planned workout and planned rest; Done as planned records and finishes", async ({
  browser,
}) => {
  const page = await freshUser(browser);
  await api(page, "patch", "/api/profile", { time_zone: zone, units: "us" });
  await api(page, "post", "/api/planned-workouts", {
    id: crypto.randomUUID(),
    local_date: today,
    name: "Easy run",
    activity_type: "run",
  });
  await api(page, "post", "/api/planned-rest", { id: crypto.randomUUID(), local_date: today });
  await page.reload();
  const section = page.getByRole("region", { name: "Today's plan" });
  await expect(section.getByText("An open day")).toHaveCount(0);
  const run = section.getByRole("article", { name: "Easy run" });
  await expect(run).toContainText("Not recorded");
  await expect(section.getByRole("button", { name: `Rest day, ${long(today)}` })).toBeVisible();
  // Rest offers Done and Something else; the run Record run, Done as planned
  // and Other options, which holds Skipped (T73, mock 1).
  await expect(section.getByRole("button", { name: "Done", exact: true })).toHaveCount(1);
  await expect(run.getByRole("button", { name: "Record run" })).toBeVisible();
  await expect(section.getByRole("button", { name: "Something else" })).toHaveCount(1);
  await run.getByRole("button", { name: "Other options" }).click();
  const options = page.getByRole("dialog", { name: "Easy run" });
  await expect(options.getByRole("button", { name: "Skipped" })).toBeVisible();
  await expect(options.getByRole("button", { name: "Did something else" })).toHaveCount(0);
  await options.getByRole("button", { name: "Close" }).click();
  await section.evaluate((el) => el.scrollIntoView({ block: "start" }));
  await shot(page, "today-plans");

  // Done as planned on the run: recorded at once, then Finish to confirm.
  await run.getByRole("button", { name: "Done as planned" }).click();
  const sheet = page.getByRole("dialog", { name: "Finish Easy run" });
  await expect(sheet.getByText("Koach suggests “Done”")).toBeVisible();
  await shot(page, "today-plan-done");
  await sheet.getByRole("button", { name: "Save workout" }).click();
  await expect(sheet).toBeHidden();
  await expect(run).toContainText("Done");
  // Recorded, so its buttons go; the rest keeps its own.
  await expect(run.getByRole("button", { name: "Done as planned" })).toHaveCount(0);
  await expect(section.getByRole("button", { name: "Done", exact: true })).toHaveCount(1);
  await page.close();
});
