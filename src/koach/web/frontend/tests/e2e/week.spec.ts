import { type Browser, type Page, expect, test } from "@playwright/test";
import { signInAs } from "./keycloak";
import { PINNED, pinnedPage } from "./koach";

// Week and Earlier (T23, UI-5, UI-6) from a log recorded through the API, with
// synthetic data only. This User plans nothing, so every day is open; plan
// items and planned rest have their own spec (plans.spec.ts, T15).

const zone = "America/New_York";
const DAY = 86_400_000;

// Dates in the profile's zone, as Koach reads them (constitution 6.1).
const today = new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(PINNED);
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

async function newPage(browser: Browser) {
  return pinnedPage(browser, {
    storageState: { cookies: [], origins: [] },
    timezoneId: zone,
    locale: "en-US",
  });
}

// Each run starts its synthetic User from nothing, as season.spec.ts does.
async function freshUser(browser: Browser): Promise<Page> {
  const user = `week-${test.info().project.name}`;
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

async function api(page: Page, method: "post" | "patch", path: string, data: object) {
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

async function seed(page: Page): Promise<Map<string, string>> {
  await api(page, "patch", "/api/profile", { time_zone: zone, units: "us" });
  const season = await api(page, "post", "/api/seasons", {
    id: crypto.randomUUID(),
    name: "Winter strength",
    starts_on: plus(monday, -42),
    current: true,
  });
  const goal = await api(page, "post", "/api/goals", {
    id: crypto.randomUUID(),
    season_id: season.id,
    title: "Body weight 170 to 176 lb",
    started_on: plus(monday, -42),
    kind: "keep",
    reads: "body_weight",
    direction: "between",
    threshold: "170",
    threshold_high: "176",
    load_unit: "lb",
    first_system: { id: crypto.randomUUID(), title: "Weekday eating" },
  });
  const habit = (fields: object) =>
    api(page, "post", "/api/habits", {
      id: crypto.randomUUID(),
      system_id: goal.system.id,
      started_on: plus(monday, -42),
      ...fields,
    });
  await habit({
    title: "Home-cooked meals",
    period: "week",
    measure: "count",
    matcher: "meals",
    target: { value: "10", direction: "at_least" },
  });
  await habit({
    title: "Ultra-processed",
    period: "week",
    measure: "amount",
    matcher: "food_label",
    food_label: "ultra_processed",
    target: { value: "3", direction: "at_most" },
  });
  await habit({
    title: "56,000 steps",
    period: "week",
    measure: "amount",
    matcher: "measurement",
    measurement_kind: "steps",
    target: { value: "56000", direction: "at_least" },
  });
  await habit({ title: "Alcohol-free week", period: "week", measure: "check_in" });
  // A day habit stays on Today, not in the week.
  await habit({
    title: "8,000 steps",
    period: "day",
    measure: "amount",
    matcher: "measurement",
    measurement_kind: "steps",
  });

  const meal = (date: string, time: string, description: string, portions: object[]) =>
    api(page, "post", "/api/meals", {
      id: crypto.randomUUID(),
      local_date: date,
      local_time: time,
      description,
      portions,
    });
  const day = async (date: string, n: number) => {
    await meal(date, "07:40", "Oats and blueberries", [
      { food: "Oats", calories: "300", protein: "10", labels: ["whole_grain"] },
      { food: "Blueberries", calories: "60", labels: ["fruit"] },
    ]);
    await meal(date, "12:30", n % 2 ? "Lentil soup and crisps" : "Lentil soup", [
      { food: "Lentil soup", calories: "420", protein: "24", labels: ["legume", "vegetable"] },
      ...(n % 2 ? [{ food: "Crisps", calories: "160", labels: ["ultra_processed"] }] : []),
    ]);
    if (n % 3 === 0) {
      await api(page, "post", "/api/drinks", {
        id: crypto.randomUUID(),
        local_date: date,
        what: "Sparkling water",
        volume: { value: "12", unit: "fl_oz" },
      });
    }
    await api(page, "post", "/api/measurements", {
      id: crypto.randomUUID(),
      kind: "steps",
      local_date: date,
      value: { value: String(6200 + n * 900), unit: "count" },
    });
    if (n % 2 === 0) {
      await meal(date, "19:15", "Salmon, rice and greens", [
        { food: "Salmon", calories: "380", protein: "34" },
        { food: "Rice", calories: "240", labels: ["whole_grain"] },
        { food: "Greens", calories: "40", labels: ["vegetable"] },
      ]);
      await api(page, "post", "/api/measurements", {
        id: crypto.randomUUID(),
        kind: "body_weight",
        local_date: date,
        local_time: "06:55",
        value: { value: (174.2 - n * 0.2).toFixed(1), unit: "lb" },
      });
    }
  };
  // This week up to today, leaving its second day open; the three weeks before
  // every other day; nothing four weeks back; one drink five weeks back.
  for (let i = 0; plus(monday, i) <= today && i < 7; i++)
    if (i !== 1) await day(plus(monday, i), i);
  for (let w = 1; w <= 3; w++) {
    for (let i = 0; i < 7; i += 2) await day(plus(monday, -7 * w + i), i + w);
  }
  // A strength workout with sets this Monday, and a run in each of the three
  // weeks before; nothing four weeks back.
  const found = await page.request.get("/api/exercises");
  expect(found.ok(), await found.text()).toBe(true);
  const library = new Map<string, string>(
    (await found.json()).exercises.map((e: { name: string; id: string }) => [e.name, e.id]),
  );
  const lift = (name: string, reps: number, lb: string) => ({
    exercise_id: library.get(name),
    reps,
    load: { value: lb, unit: "lb" },
  });
  await api(page, "post", "/api/training-sessions", {
    id: crypto.randomUUID(),
    local_date: monday,
    local_time: "17:30",
    activity_type: "strength",
    duration_seconds: 3000,
    sets: [
      lift("Back squat", 5, "185"),
      lift("Back squat", 5, "185"),
      lift("Back squat", 5, "185"),
      lift("Bench press", 5, "135"),
      lift("Bench press", 5, "135"),
    ],
  });
  for (let w = 1; w <= 3; w++) {
    await api(page, "post", "/api/training-sessions", {
      id: crypto.randomUUID(),
      local_date: plus(monday, -7 * w + 2),
      local_time: "06:30",
      activity_type: "run",
      distance: { value: (3 + w * 0.1).toFixed(1), unit: "mi" },
      duration_seconds: 1800 + w * 60,
    });
  }
  await api(page, "post", "/api/drinks", {
    id: crypto.randomUUID(),
    local_date: plus(monday, -35 + 3),
    what: "Hot chocolate",
    calories: "220",
  });
  return library;
}

test("Week and the Log: the week's days and habits, then the log a week at a time", async ({
  browser,
}) => {
  const page = await freshUser(browser);
  const library = await seed(page);

  // Requests per screen: a fixed set of reads, and one range read per week
  // the Log loads, never one per day or entry (no N+1 on Neon).
  const reads: string[] = [];
  const weeksRead: string[] = [];
  const trainingRead: string[] = [];
  const plansRead: string[] = [];
  let inFlight = 0;
  page.on("request", (r) => {
    const url = new URL(r.url());
    if (!url.pathname.startsWith("/api/")) return;
    inFlight += 1;
    reads.push(`${r.method()} ${url.pathname}`);
    const from = url.searchParams.get("from") ?? "";
    if (url.pathname === "/api/entries") weeksRead.push(from);
    if (url.pathname === "/api/training-sessions") trainingRead.push(from);
    if (url.pathname === "/api/plan-items") plansRead.push(from);
  });
  const done = () => {
    inFlight -= 1;
  };
  page.on("requestfinished", (r) => new URL(r.url()).pathname.startsWith("/api/") && done());
  page.on("requestfailed", (r) => new URL(r.url()).pathname.startsWith("/api/") && done());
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
  const earlierWeeks = page.locator("[data-log-week]");
  // Every read since the Log opened, besides the profile, is an entries,
  // training or plan-items read of a week not read before, the three reads in
  // step, and each week read since `from` added a week.
  const oneReadPerWeek = async (from: number, weeksBefore: number) => {
    expect(reads.filter((r) => r !== "GET /api/profile").length).toBe(
      weeksRead.length + trainingRead.length + plansRead.length,
    );
    expect([...trainingRead].sort()).toEqual([...weeksRead].sort());
    expect([...plansRead].sort()).toEqual([...weeksRead].sort());
    expect(new Set(weeksRead).size, weeksRead.join(" ")).toBe(weeksRead.length);
    expect(weeksRead.length - from).toBe((await earlierWeeks.count()) - weeksBefore);
  };

  await page.getByRole("link", { name: "Week" }).first().click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Week");
  await expect(page.getByText(/^This week · /)).toBeVisible();
  const habits = page.getByRole("region", { name: "This week's habits" });
  await expect(habits.getByRole("listitem")).toHaveCount(4);
  await expect(habits).not.toContainText("8,000 steps");
  await expect(habits.getByRole("listitem").filter({ hasText: "Alcohol-free week" })).toContainText(
    "—",
  );
  const days = page.getByRole("region", { name: /^Days, / });
  // The seven day rows, not the entry rows nested inside them.
  const dayRows = days.locator(":scope > ul > li");
  await expect(dayRows).toHaveCount(7);
  const strip = page.getByRole("list", { name: "The week at a glance" }).getByRole("listitem");
  if (test.info().project.name === "desktop") {
    // On the web the days are seven columns (A7), which the strip would repeat.
    await expect(days.locator(":scope > ul")).toHaveCSS("display", "grid");
    await expect(strip).toHaveCount(0);
  } else {
    // Nothing is planned, so the strip marks only the days with a workout recorded.
    await expect(strip).toHaveCount(7);
    await expect(strip.filter({ hasText: "planned" })).toHaveCount(0);
    // This Monday's strength workout is the week's one recorded.
    await expect(strip.filter({ hasText: "a workout recorded" })).toHaveCount(1);
    await expect(strip.first()).toContainText("a workout recorded");
  }
  await expect(days.getByText("Today", { exact: true })).toBeVisible();
  await quiet();
  expect([...new Set(reads)].sort()).toEqual(
    [
      "GET /api/entries",
      "GET /api/off-days",
      "GET /api/plan-items",
      "GET /api/profile",
      "GET /api/progress",
      "GET /api/seasons/current",
      "GET /api/training-sessions",
    ].sort(),
  );
  // The week's own reads, once each: the Log is its own screen.
  expect(weeksRead).toEqual([monday]);
  expect(plansRead).toEqual([monday]);
  await page.evaluate(() => window.scrollTo(0, 0));
  await shot(page, "week");

  // A day's workouts show on the day, the rest of it is in the Log, and its
  // "+" offers what can be added to it.
  const first = dayRows.first();
  await expect(
    first.getByRole("button", { name: /^Strength workout 2 exercises · 5 working sets · 50 min/ }),
  ).toBeVisible();
  await first.getByRole("button", { name: /^Add to / }).click();
  await expect(first.getByRole("button", { name: "Log a workout" })).toBeVisible();
  await expect(first.getByRole("button", { name: "Sleep or weight" })).toBeVisible();
  await expect(first.getByRole("button", { name: "How was the day?" })).toBeVisible();
  await shot(page, "week-day-open");
  // Steps as on Today: a day with steps opens them to change, not a second entry.
  await first.getByRole("button", { name: "Steps", exact: true }).click();
  const steps = page.getByRole("dialog", { name: "Steps" });
  await expect(steps.getByLabel("Steps")).toHaveValue("6200");
  await steps.getByRole("button", { name: "Close" }).click();
  await expect(steps).toBeHidden();

  // The Log starts with this week, each day in one line above its entries,
  // loads the weeks before on scroll, one range read each, and stops by itself
  // after a week with nothing recorded.
  for (const list of [reads, weeksRead, trainingRead, plansRead]) list.length = 0;
  await page.getByRole("link", { name: /^Log/ }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Log");
  const earlier = page.getByRole("region", { name: "Log" });
  const monday0 = earlier.getByRole("article", { name: long(monday) });
  await expect(monday0.getByRole("heading")).toContainText("1 workout");
  await expect(monday0.getByRole("button", { name: /^Oats/ })).toBeVisible();
  await quiet();
  expect(weeksRead[0]).toBe(monday);
  let mark = 0;
  let weeksBefore = 0;
  await expect(async () => {
    await page.mouse.wheel(0, 4000);
    await expect(earlier.getByText(/^Nothing recorded /)).toBeVisible({ timeout: 1000 });
  }).toPass();
  await quiet();
  await expect(earlierWeeks).toHaveCount(5);
  await oneReadPerWeek(mark, weeksBefore);
  await expect(earlier.getByText(/^Nothing recorded /)).toContainText(
    new Date(`${plus(monday, -28)}T12:00:00Z`).toLocaleDateString("en-US", {
      timeZone: "UTC",
      month: "short",
      day: "numeric",
    }),
  );
  await shot(page, "log-stopped");

  // Look further back finds the drink five weeks ago.
  await earlier.getByRole("button", { name: "Look further back" }).click();
  await expect(earlier.getByRole("button", { name: /^Hot chocolate/ })).toBeVisible();

  // Each filter shows only its kind, from the weeks loaded. A filter reads
  // nothing itself; a shorter list may bring the foot into view and load a week.
  await page.evaluate(() => window.scrollTo(0, 0));
  await quiet();
  mark = weeksRead.length;
  weeksBefore = await earlierWeeks.count();
  const filters = earlier.getByRole("group", { name: "Filter the log" });
  await expect(filters.getByRole("button")).toHaveText([
    "Everything",
    "Training",
    "Meals",
    "Drinks",
    "Reflections",
    "Measurements",
    "Plans",
  ]);
  await shot(page, "log-everything");
  for (const [label, shows, hides] of [
    ["Training", /^Run workout/, /^Oats/],
    ["Meals", /^Lentil soup/, /^Run workout/],
    ["Drinks", /^Sparkling water/, /^Oats/],
    ["Measurements", /^Body weight/, /^Sparkling water/],
  ] as const) {
    await filters.getByRole("button", { name: label }).click();
    await expect(filters.getByRole("button", { name: label })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await expect(earlier.getByRole("button", { name: shows }).first()).toBeVisible();
    await expect(earlier.getByRole("button", { name: hides })).toHaveCount(0);
    await page.evaluate(() => window.scrollTo(0, 0));
    await shot(page, `log-${label.toLowerCase()}`);
  }
  await quiet();
  await oneReadPerWeek(mark, weeksBefore);
  // A filter stops after a week with nothing it shows, so it never reads back
  // through the whole log: the oldest weeks here hold one drink and nothing else.
  expect(weeksRead.length - mark).toBeLessThanOrEqual(1);
  await expect(earlier.getByText(/^No measurements /)).toBeVisible();

  // The week before: its habits are "Week habits", with their own progress.
  await page.getByRole("link", { name: "Week", exact: true }).first().click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Week");
  await page.getByRole("button", { name: "Previous week" }).click();
  await expect(page.getByText(/^This week · /)).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Week habits" })).toBeVisible();
  await page.evaluate(() => window.scrollTo(0, 0));
  await shot(page, "week-before");
  // Its Tuesday has nothing recorded: Steps records only steps, and Sleep or
  // weight offers only those two.
  const tuesday = dayRows.nth(1);
  await tuesday.getByRole("button", { name: /^Add to / }).click();
  await tuesday.getByRole("button", { name: "Steps", exact: true }).click();
  const addSteps = page.getByRole("dialog", { name: "Add steps" });
  await expect(addSteps.getByLabel("Steps")).toHaveValue("");
  await expect(addSteps.getByRole("radio")).toHaveCount(0);
  await addSteps.getByRole("button", { name: "Close" }).click();
  await tuesday.getByRole("button", { name: /^Add to / }).click();
  await tuesday.getByRole("button", { name: "Sleep or weight" }).click();
  const other = page.getByRole("dialog", { name: "Add a measurement" });
  await expect(other.getByRole("radio")).toHaveCount(2);
  await expect(other.getByRole("radio", { name: "Sleep" })).toBeChecked();
  await expect(other.getByRole("radio", { name: "Body weight" })).toBeVisible();
  await other.getByRole("button", { name: "Close" }).click();
  await expect(other).toHaveCount(0);
  await page.getByRole("button", { name: "This week" }).click();
  await expect(page.getByText(/^This week · /)).toBeVisible();

  // Tapping a workout opens it with its sets, as on Today.
  await days
    .getByRole("listitem")
    .first()
    .getByRole("button", { name: /^Strength workout/ })
    .click();
  const sheet = page.getByRole("dialog", { name: "Strength workout" });
  await expect(sheet.getByRole("combobox", { name: "Exercise 1" })).toHaveValue(
    library.get("Back squat") ?? "",
  );
  await shot(page, "week-workout-open");
  await sheet.getByRole("button", { name: "Close" }).click();
  await expect(sheet).toHaveCount(0);
});
