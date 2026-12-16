import { type Browser, type Page, expect, request, test } from "@playwright/test";
import { signInAs } from "./keycloak";
import { PINNED, addToToday, pinnedPage } from "./koach";

// Today (T22, UI-2 to UI-4, UI-10, UI-12, NFR-1 to NFR-3) from a log recorded
// through the API and through /mcp, with synthetic data only. The browser's
// clock is pinned to 08:00 and then 14:00 in the profile's zone. Plan items,
// planned rest and Done then Add details join when T15 lands (week/plans.ts).

const zone = "America/New_York";
const DAY = 86_400_000;
const today = new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(new Date());
const plus = (iso: string, days: number) =>
  new Date(Date.parse(`${iso}T00:00:00Z`) + days * DAY).toISOString().slice(0, 10);

/** Today at `hour`:00 on the profile's clock, found by asking Intl, so DST never matters. */
function at(hour: number): Date {
  for (let utc = 0; utc < 48; utc++) {
    const t = new Date(Date.parse(`${today}T00:00:00Z`) + utc * 3_600_000);
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: zone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "numeric",
      hourCycle: "h23",
    }).formatToParts(t);
    const get = (type: string) => parts.find((p) => p.type === type)?.value;
    if (`${get("year")}-${get("month")}-${get("day")}` === today && Number(get("hour")) === hour)
      return t;
  }
  throw new Error(`no ${hour}:00 on ${today}`);
}

async function newPage(browser: Browser) {
  return browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: zone,
    locale: "en-US",
  });
}

// Each run starts its synthetic User from nothing, as week.spec.ts does.
async function freshUser(browser: Browser): Promise<Page> {
  const user = `today-${test.info().project.name}`;
  const first = await newPage(browser);
  await signInAs(first, user);
  await expect(first).toHaveURL(/\/today$/);
  const origin = new URL(first.url()).origin;
  const erased = await first.request.post("/api/delete-all-my-data", {
    headers: { Origin: origin },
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

async function shot(page: Page, name: string, fullPage = false) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-${name}.png`),
    animations: "disabled",
    fullPage,
  });
}

async function seed(page: Page) {
  await api(page, "patch", "/api/profile", { time_zone: zone, units: "us" });
  const started = plus(today, -45);
  const season = await api(page, "post", "/api/seasons", {
    id: crypto.randomUUID(),
    name: "Winter strength",
    starts_on: started,
    current: true,
  });
  const goal = await api(page, "post", "/api/goals", {
    id: crypto.randomUUID(),
    season_id: season.id,
    title: "Body weight 170 to 176 lb",
    started_on: started,
    kind: "keep",
    reads: "body_weight",
    direction: "between",
    threshold: "170",
    threshold_high: "176",
    load_unit: "lb",
    first_system: { id: crypto.randomUUID(), title: "Everyday eating and moving" },
  });
  const habit = (fields: object) =>
    api(page, "post", "/api/habits", {
      id: crypto.randomUUID(),
      system_id: goal.system.id,
      started_on: started,
      ...fields,
    });
  // Created out of ring order: the rings still read steps, calories, protein, vegetables.
  await habit({
    title: "Three vegetable portions",
    period: "day",
    measure: "amount",
    matcher: "food_label",
    food_label: "vegetable",
    target: { value: "3", direction: "at_least" },
  });
  await habit({ title: "Screens off by 10 pm", period: "day", measure: "check_in" });
  await habit({ title: "Alcohol-free week", period: "week", measure: "check_in" });
  await habit({
    title: "140 g protein",
    period: "day",
    measure: "amount",
    matcher: "nutrient",
    nutrient: "protein",
    target: { value: "140", direction: "at_least" },
  });
  await habit({
    title: "About 2,200 kcal",
    period: "day",
    measure: "amount",
    matcher: "nutrient",
    nutrient: "calories",
    target: { value: "2200", direction: "about", tolerance: "150" },
  });
  await habit({
    title: "8,000 steps",
    period: "day",
    measure: "amount",
    matcher: "measurement",
    measurement_kind: "steps",
    target: { value: "8000", direction: "at_least" },
  });
  await habit({
    title: "Seven hours of sleep",
    period: "day",
    measure: "amount",
    matcher: "measurement",
    measurement_kind: "sleep",
    target: { value: "7", direction: "at_least" },
  });
  await habit({
    title: "Strength twice a week",
    period: "week",
    measure: "count",
    matcher: "training",
    activity_type: "strength",
    target: { value: "2", direction: "at_least" },
  });

  const oats = await api(page, "post", "/api/usual-meals", {
    id: crypto.randomUUID(),
    name: "Oats and berries",
    portions: [
      { food: "Rolled oats", calories: "300", protein: "10", labels: ["whole_grain"] },
      { food: "Blueberries", calories: "60", labels: ["fruit"] },
      { food: "Greek yoghurt", calories: "100", protein: "17" },
      { food: "Spinach", calories: "10", labels: ["vegetable"] },
    ],
  });
  const bowl = await api(page, "post", "/api/usual-meals", {
    id: crypto.randomUUID(),
    name: "Lentil bowl",
    portions: [{ food: "Lentil soup", calories: "420", protein: "24", labels: ["legume"] }],
  });
  const meal = (usual: string, date: string, time: string) =>
    api(page, "post", "/api/meals", {
      id: crypto.randomUUID(),
      local_date: date,
      local_time: time,
      usual_meal_id: usual,
    });
  // The lentil bowl is recorded most often, but at lunch: the usual breakfast is the oats.
  for (const days of [1, 2, 3]) await meal(bowl.id, plus(today, -days), "12:30:00");
  for (const days of [1, 2]) await meal(oats.id, plus(today, -days), "07:30:00");
  await api(page, "post", "/api/measurements", {
    id: crypto.randomUUID(),
    kind: "body_weight",
    local_date: plus(today, -1),
    local_time: "06:55",
    value: { value: "174.2", unit: "lb" },
  });

  // Today, before 08:00: six entries, so the log shows five and "Show all 6".
  const measure = (kind: string, value: object, time: string | null) =>
    api(page, "post", "/api/measurements", {
      id: crypto.randomUUID(),
      kind,
      local_date: today,
      local_time: time,
      value,
    });
  await measure("sleep", { value: "7.4", unit: "h" }, "06:40");
  await measure("steps", { value: "4100", unit: "count" }, null);
  await api(page, "post", "/api/training-sessions", {
    id: crypto.randomUUID(),
    local_date: today,
    local_time: "06:00",
    activity_type: "run",
    distance: { value: "3.1", unit: "mi" },
    duration_seconds: 1740,
  });
  for (const [what, time] of [
    ["Water", "06:35"],
    ["Black tea", "06:50"],
  ])
    await api(page, "post", "/api/drinks", {
      id: crypto.randomUUID(),
      local_date: today,
      local_time: time,
      what,
    });
  // An external agent records a coffee through /mcp with its own key.
  const key = await api(page, "post", "/api/api-keys", {
    id: crypto.randomUUID(),
    name: "Claude Code",
  });
  const mcp = await request.newContext({ baseURL: new URL(page.url()).origin });
  const called = await mcp.post("/mcp", {
    headers: {
      Authorization: `Bearer ${key.key}`,
      Accept: "application/json, text/event-stream",
      "MCP-Protocol-Version": "2025-06-18",
    },
    data: {
      jsonrpc: "2.0",
      id: 1,
      method: "tools/call",
      params: {
        name: "record_drink",
        arguments: {
          id: crypto.randomUUID(),
          local_date: today,
          local_time: "07:10:00",
          what: "Coffee with milk",
        },
      },
    },
  });
  expect(called.ok(), await called.text()).toBe(true);
  const result = (await called.json()).result;
  expect(result.isError, JSON.stringify(result)).toBe(false);
  await mcp.dispose();
}

test("Today: numbers, check-ins, the log and the breakfast suggestion through the morning and afternoon", async ({
  browser,
}) => {
  const page = await freshUser(browser);
  await seed(page);
  const phone = test.info().project.name === "phone";

  // Requests per screen: each of Today's reads once, whatever the day holds.
  const reads: string[] = [];
  let inFlight = 0;
  const isApi = (url: string) => new URL(url).pathname.startsWith("/api/");
  page.on("request", (r) => {
    if (!isApi(r.url())) return;
    inFlight += 1;
    reads.push(`${r.method()} ${new URL(r.url()).pathname}`);
  });
  const settled = (r: { url: () => string }) => {
    if (isApi(r.url())) inFlight -= 1;
  };
  page.on("requestfinished", settled);
  page.on("requestfailed", settled);
  // Polls until nothing is in flight and no read started since the last poll.
  const quiet = async () => {
    let last = -1;
    await expect(() => {
      const now = reads.length;
      const still = inFlight === 0 && now === last;
      last = now;
      expect(still).toBe(true);
    }).toPass({ intervals: [400] });
  };

  await page.clock.setFixedTime(at(8));
  reads.length = 0;
  await page.goto("/today");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Today");
  const breakfast = page.getByRole("button", {
    name: "Record your usual breakfast, Oats and berries",
  });
  // One suggestion at most: the usual breakfast in the morning. Everything else is in the add row.
  await expect(breakfast).toHaveText("Oats and berries");
  const log = page.getByRole("region", { name: "Today's log" });
  await expect(log.getByRole("button", { name: /^Coffee with milk/ })).toBeVisible();
  await quiet();
  expect(reads.filter((r) => r !== "GET /api/auth/me").sort()).toEqual(
    [
      "GET /api/entries",
      "GET /api/off-days",
      // Today's offer line (T41), even with no offer open.
      "GET /api/offers",
      "GET /api/plan-items",
      "GET /api/profile",
      "GET /api/progress",
      "GET /api/seasons/current",
      "GET /api/training-sessions",
      // The workout in progress, so any device resumes it (T74).
      "GET /api/training-sessions/in-progress",
      "GET /api/usual-meals",
    ].sort(),
  );

  // The header: weekday and date, the season and its week (seven weeks in).
  await expect(page.getByText(/Week 7 of Winter strength$/)).toBeVisible();
  // Up to four numbers in the fixed order, an empty bar when nothing is recorded.
  const rings = page.getByRole("list", { name: "Today at a glance" }).getByRole("listitem");
  await expect(rings).toHaveCount(4);
  await expect(rings.nth(0)).toContainText("4,100");
  await expect(rings.nth(0)).toContainText("Steps");
  // Recorded steps offer no Add; that is for a day with none yet (A3).
  await expect(rings.nth(0).getByRole("button", { name: "Add steps" })).toHaveCount(0);
  await expect(rings.nth(1)).toContainText("Calories");
  await expect(rings.nth(2)).toContainText("Protein");
  await expect(rings.nth(3)).toContainText("Vegetables");
  await expect(rings.nth(0).locator("[data-bar=filled]")).toHaveCount(1);
  await expect(rings.nth(1).locator("[data-bar=empty]")).toHaveCount(1);
  await expect(rings.nth(0)).toContainText("4,100 steps; target at least 8,000 · In progress");
  // Nothing is planned until T15: an open day, a positive state.
  await expect(page.getByRole("region", { name: "Today's plan" })).toContainText("An open day");
  // The day's habits and the weekly check-in, one line each, each check-in with
  // Yes and No; the week's strength is one line that opens Week.
  const habits = page.getByRole("region", { name: "Check-ins" });
  await expect(habits.getByRole("listitem")).toHaveCount(3);
  await expect(
    habits
      .getByRole("listitem")
      .filter({ hasText: "Alcohol-free week" })
      .getByRole("button", { name: "Yes", exact: true }),
  ).toBeVisible();
  // The week's counts are on Week, not repeated here.
  await expect(page.getByRole("link", { name: /^This week/ })).toHaveCount(0);
  await expect(habits.getByRole("listitem").filter({ hasText: "Seven hours" })).toContainText(
    "7.4 of 7 h",
  );
  // The log: newest five, the external agent's name on its row, then Show all.
  await expect(log.getByRole("button", { name: /^Coffee with milk Claude Code/ })).toBeVisible();
  await expect(log.getByRole("listitem")).toHaveCount(5);
  await expect(log.getByRole("button", { name: "Show all 6" })).toBeVisible();
  await page.evaluate(() => window.scrollTo(0, 0));
  await shot(page, "today-0800");
  await shot(page, "today-0800-full", true);

  // A check-in from its row.
  const screens = habits.getByRole("listitem").filter({ hasText: "Screens off" });
  await screens.getByRole("button", { name: "Yes", exact: true }).click();
  await expect(screens.getByRole("button", { name: "Yes", exact: true })).toHaveAttribute(
    "aria-pressed",
    "true",
  );

  // The usual breakfast in one tap. A tap that doesn't reach Koach says so, and
  // tapping again records the meal once (NFR-3, constitution 3.4); the log,
  // the rings and the chips follow.
  // The first tap reaches Koach and only its answer is lost, so a retry with a
  // new ID would record the breakfast twice.
  let lose = true;
  await page.route("**/api/meals", async (route) => {
    if (!lose) return route.fallback();
    await route.fetch();
    await route.abort("internetdisconnected");
  });
  await breakfast.click();
  await expect(page.getByRole("alert")).toHaveText("Your breakfast wasn't saved. Tap it again.");
  await shot(page, "today-breakfast-not-saved");
  lose = false;
  await breakfast.click();
  await expect(log.getByRole("button", { name: /^Oats and berries/ })).toBeVisible();
  await expect(breakfast).toHaveCount(0);
  await expect(rings.nth(1)).toContainText("470");
  await expect(rings.nth(2)).toContainText("27");
  await expect(rings.nth(3)).toContainText("1");
  await expect(log.getByRole("button", { name: "Show all 7" })).toBeVisible();
  await log.getByRole("button", { name: "Show all 7" }).click();
  await expect(log.getByRole("listitem")).toHaveCount(7);
  await page.evaluate(() => window.scrollTo(0, 0));
  await shot(page, "today-after-breakfast");

  // A failed save keeps what was typed, and Save again records it once (NFR-3).
  let fail = true;
  await page.route("**/api/measurements**", (route) =>
    fail ? route.abort("internetdisconnected") : route.fallback(),
  );
  await addToToday(page, "Steps");
  const steps = page.getByRole("dialog", { name: "Steps" });
  await steps.getByLabel("Steps").fill("9,250");
  await steps.getByRole("button", { name: "Save" }).click();
  await expect(steps.getByRole("alert")).toHaveText(
    "That didn't reach Koach. What you typed is still here.",
  );
  await expect(steps.getByLabel("Steps")).toHaveValue("9,250");
  await expect(steps.getByRole("button", { name: "Save again" })).toBeVisible();
  await shot(page, "today-failed-save");
  fail = false;
  await steps.getByRole("button", { name: "Save again" }).click();
  await expect(steps).toHaveCount(0);
  await expect(log).toContainText("9,250 steps");
  // Reached: the number turns pine.
  await expect(rings.nth(0)).toContainText("9,250");
  await expect(rings.nth(0).locator(".text-pine-strong")).toHaveCount(1);

  // At 14:00.
  await page.clock.setFixedTime(at(14));
  await page.reload();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Today");
  await expect(rings.nth(0)).toContainText("9,250");
  await page.evaluate(() => window.scrollTo(0, 0));
  await shot(page, "today-1400");
  if (!phone) await shot(page, "today-1400-full", true);
});

test("Steps not yet recorded on Today offer Add, which opens the day's steps (A3)", async ({
  browser,
}) => {
  const page = await freshUser(browser);
  await api(page, "patch", "/api/profile", { time_zone: zone, units: "us" });
  const started = plus(today, -7);
  const season = await api(page, "post", "/api/seasons", {
    id: crypto.randomUUID(),
    name: "Steps season",
    starts_on: started,
    current: true,
  });
  const goal = await api(page, "post", "/api/goals", {
    id: crypto.randomUUID(),
    season_id: season.id,
    title: "Body weight 170 to 176 lb",
    started_on: started,
    kind: "keep",
    reads: "body_weight",
    direction: "between",
    threshold: "170",
    threshold_high: "176",
    load_unit: "lb",
    first_system: { id: crypto.randomUUID(), title: "Move" },
  });
  await api(page, "post", "/api/habits", {
    id: crypto.randomUUID(),
    system_id: goal.system.id,
    started_on: started,
    title: "8,000 steps",
    period: "day",
    measure: "amount",
    matcher: "measurement",
    measurement_kind: "steps",
    target: { value: "8000", direction: "at_least" },
  });
  await page.goto("/today");
  const ring = page.getByRole("list", { name: "Today at a glance" }).getByRole("listitem").first();
  await expect(ring).toContainText("—");
  await ring.getByRole("button", { name: "Add steps" }).click();
  const sheet = page.getByRole("dialog", { name: "Add steps" });
  await sheet.getByLabel("Steps").fill("5,000");
  await sheet.getByRole("button", { name: "Save" }).click();
  await expect(sheet).toHaveCount(0);
  await expect(ring).toContainText("5,000");
  await expect(ring.getByRole("button", { name: "Add steps" })).toHaveCount(0);
  await page.close();
});

// Day by day (Matt, 8 Dec) at the pinned instant: Sunday 22:30 in New York, already
// Monday in UTC. Today is Sunday, so Monday is never offered, even by the URL.
test("Today steps back a day at a time, by ?date=, and adds to the day it shows", async ({
  browser,
}) => {
  const pinned = (options = {}) =>
    pinnedPage(browser, {
      storageState: { cookies: [], origins: [] },
      timezoneId: zone,
      locale: "en-US",
      ...options,
    });
  const user = `today-${test.info().project.name}`;
  const first = await pinned();
  await signInAs(first, user);
  await expect(first).toHaveURL(/\/today$/);
  const erased = await first.request.post("/api/delete-all-my-data", {
    headers: { Origin: new URL(first.url()).origin },
  });
  expect(erased.ok()).toBe(true);
  await first.close();
  const page = await pinned();
  await signInAs(page, user);
  await expect(page).toHaveURL(/\/today$/);

  const sunday = new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(PINNED);
  expect(sunday).toBe("2026-12-06");
  const saturday = plus(sunday, -1);
  await api(page, "patch", "/api/profile", { time_zone: zone, units: "us" });
  await api(page, "post", "/api/drinks", {
    id: crypto.randomUUID(),
    local_date: saturday,
    local_time: "09:00:00",
    what: "Saturday espresso",
  });

  await page.goto("/today");
  const days = page.getByRole("navigation", { name: "Days" });
  const prevDay = days.getByRole("link", { name: /^Previous day/ });
  const jumpToday = days.getByRole("link", { name: "Today", exact: true });
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Today");
  await expect(days.getByRole("link", { name: /^Next day/ })).toHaveCount(0);
  await expect(jumpToday).toHaveCount(0);
  await expect(page.getByText("Saturday espresso")).toHaveCount(0);
  const prevBoxOnToday = await prevDay.boundingBox();
  expect(prevBoxOnToday).not.toBeNull();

  await days.getByRole("link", { name: "Previous day, Saturday, Dec 5" }).click();
  await expect(page).toHaveURL(/\/today\?date=2026-12-05$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Yesterday");
  await expect(jumpToday).toBeVisible();
  // On a phone, Today sits before the arrows so stepping back never shifts the left arrow.
  if (test.info().project.name === "phone") {
    const prevBoxOnYesterday = await prevDay.boundingBox();
    expect(prevBoxOnYesterday).not.toBeNull();
    expect(prevBoxOnYesterday?.x).toBe(prevBoxOnToday?.x);
  }
  const log = page.getByRole("region", { name: "This day's log" });
  await expect(log.getByText("Saturday espresso")).toBeVisible();

  // Added on Saturday, the drink is Saturday's, and a reload keeps the day.
  await log.getByRole("button", { name: "Add", exact: true }).click();
  await page
    .getByRole("dialog", { name: "Add to this day" })
    .getByRole("button", { name: "Log a drink", exact: true })
    .click();
  const drink = page.getByRole("dialog", { name: "Add a drink" });
  await drink.getByLabel("What").fill("Saturday water");
  await drink.getByRole("button", { name: "Save" }).click();
  await expect(drink).toBeHidden();
  await expect(log.getByText("Saturday water")).toBeVisible();
  const read = await page.request.get(`/api/entries?from=${saturday}&to=${saturday}`);
  expect(JSON.stringify(await read.json())).toContain("Saturday water");
  await page.reload();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Yesterday");
  await expect(page.getByText("Saturday water")).toBeVisible();
  await expect(jumpToday).toBeVisible();
  await shot(page, "today-yesterday");

  // Stepping back several days keeps Today visible; Next day steps forward one day,
  // and Today jumps straight back to NY's Sunday.
  await days.getByRole("link", { name: "Previous day, Friday, Dec 4" }).click();
  await days.getByRole("link", { name: "Previous day, Thursday, Dec 3" }).click();
  await expect(page).toHaveURL(/\/today\?date=2026-12-03$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Thursday");
  await expect(jumpToday).toBeVisible();
  await days.getByRole("link", { name: "Next day, Friday, Dec 4" }).click();
  await expect(page).toHaveURL(/\/today\?date=2026-12-04$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Friday");
  await expect(jumpToday).toBeVisible();
  await jumpToday.click();
  await expect(page).toHaveURL(/\/today$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Today");
  await expect(page.getByText("Sunday, December 6")).toBeVisible();
  await expect(jumpToday).toHaveCount(0);
  await expect(page.getByText("Saturday water")).toHaveCount(0);
  await shot(page, "today-days");

  // Monday is UTC's date, not New York's: the URL can't reach past today, and Today stays hidden.
  await page.goto("/today?date=2026-12-07");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Today");
  await expect(jumpToday).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Today's log" })).toBeVisible();

  // Explicit ?date= for NY's today also counts as today, so Today stays hidden.
  await page.goto("/today?date=2026-12-06");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Today");
  await expect(jumpToday).toHaveCount(0);
  await page.close();
});
