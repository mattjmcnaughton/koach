import { type Browser, type Page, expect, test } from "@playwright/test";
import { signInAs } from "./keycloak";
import { routeOnce } from "./routes";
import { openSystems } from "./season";

// Off days and the confirmation sheet on screen (T43, PLAN-8 to PLAN-10, UI-2,
// UI-4, UI-5, UI-10, SEA-11), from data recorded through the API, with
// synthetic data only. Dates are relative to today in the profile's zone.

const zone = "America/New_York";
const DAY = 86_400_000;

const today = new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(new Date());
const plus = (iso: string, days: number) =>
  new Date(Date.parse(`${iso}T00:00:00Z`) + days * DAY).toISOString().slice(0, 10);
const weekday = (iso: string) => (new Date(`${iso}T00:00:00Z`).getUTCDay() + 6) % 7;
// Another day of this week, never yesterday (the seed's off day): tomorrow,
// or Friday on a Sunday.
const other = weekday(today) === 6 ? plus(today, -2) : plus(today, 1);
const long = (iso: string) =>
  new Date(`${iso}T12:00:00Z`).toLocaleDateString("en-US", {
    timeZone: "UTC",
    weekday: "long",
    month: "short",
    day: "numeric",
  });

/** The instant at `hour`:00 today on the profile's clock. */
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

// Each run starts its synthetic User from nothing, as plans.spec.ts does.
async function freshUser(browser: Browser): Promise<Page> {
  const user = `off-${test.info().project.name}`;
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

// A season with a steps ring and a check-in, steps recorded on the days
// before today, and yesterday's steps on an off day set through the API.
async function seed(page: Page) {
  await api(page, "patch", "/api/profile", { time_zone: zone, units: "us" });
  const started = plus(today, -20);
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
    first_system: { id: crypto.randomUUID(), title: "Everyday moving" },
  });
  const habit = (fields: object) =>
    api(page, "post", "/api/habits", {
      id: crypto.randomUUID(),
      system_id: goal.system.id,
      started_on: started,
      ...fields,
    });
  await habit({
    title: "8,000 steps",
    period: "day",
    measure: "amount",
    matcher: "measurement",
    measurement_kind: "steps",
    target: { value: "8000", direction: "at_least" },
  });
  await habit({ title: "Screens off by 10 pm", period: "day", measure: "check_in" });
  for (const [days, steps] of [
    [-3, "9200"],
    [-2, "6100"],
  ] as const) {
    await api(page, "post", "/api/measurements", {
      id: crypto.randomUUID(),
      kind: "steps",
      local_date: plus(today, days),
      local_time: null,
      value: { value: steps, unit: "count" },
    });
  }
  // Yesterday: nothing planned, so the set needs no basis.
  await api(page, "put", `/api/off-days/${plus(today, -1)}`, { remove_plan_item_ids: [] });
}

async function plan(page: Page, date: string, body: object) {
  return api(page, "post", "/api/planned-workouts", {
    id: crypto.randomUUID(),
    local_date: date,
    ...body,
  });
}

test("Today on an off day: a stone card, Off in the numbers, nothing to answer", async ({
  browser,
}) => {
  const page = await freshUser(browser);
  await seed(page);
  await page.clock.setFixedTime(at(8));
  await page.goto("/today");
  const plan = page.getByRole("region", { name: "Today's plan" });
  await expect(plan).toContainText("An open day");

  // Nothing is planned, so it is an off day at once, with no sheet.
  await plan.getByRole("button", { name: "Take the day off" }).click();
  const card = plan.getByRole("article", { name: "Off day" });
  await expect(card).toContainText("Set aside from the season.");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  const rings = page.getByRole("list", { name: "Today at a glance" }).getByRole("listitem");
  await expect(rings.first()).toContainText("Off");
  await expect(rings.first()).toContainText("8,000 steps: Off day, not judged");
  // A check-in reads Off too, with no Yes and No to answer.
  const habits = page.getByRole("region", { name: "Check-ins" });
  await expect(habits.getByRole("listitem")).toContainText("Off day, not judged");
  await expect(habits.getByRole("button", { name: /Yes|No/ })).toHaveCount(0);
  await shot(page, "today-off-day");

  // Clearing is direct: the open day comes back.
  await card.getByRole("button", { name: "Clear off day" }).click();
  await expect(plan).toContainText("An open day");
  await page.close();
});

test("Week: the confirmation sheet lists the plans, refreshes on a conflict, and sets the off day", async ({
  browser,
}) => {
  const page = await freshUser(browser);
  await seed(page);
  await api(page, "post", "/api/planned-rest", { id: crypto.randomUUID(), local_date: other });
  await plan(page, other, { name: "Easy run", activity_type: "run" });

  await page.goto("/week");
  const days = page.getByRole("region", { name: /^Days, / });
  const row = days.locator(":scope > ul > li").nth(weekday(other));
  await expect(row.getByRole("heading")).toHaveAccessibleName(long(other));
  await expect(row).toContainText("Easy run");
  // Yesterday's off day, set through the API, reads on its row.
  if (weekday(today) > 0) {
    const yesterday = days.locator(":scope > ul > li").nth(weekday(plus(today, -1)));
    await expect(yesterday.getByText("Off day", { exact: true })).toBeVisible();
  }

  // Planned after a preview that listed nothing: the set without a basis is
  // refused and changes nothing, so the sheet lists what is there.
  await routeOnce(page, `**/api/off-days/${other}/preview`, (route) =>
    route.fulfill({
      json: { on_date: other, off_day: null, lines: [], count: 0, basis: [] },
    }),
  );
  const addTo = row.getByRole("button", { name: `Add to ${long(other)}` });
  await addTo.click();
  await row.getByRole("button", { name: "Take the day off" }).click();
  const sheet = page.getByRole("dialog", { name: `Off day on ${long(other)}` });
  const lines = sheet.getByRole("list", { name: "What will change" }).getByRole("listitem");
  await expect(lines).toHaveText(["Planned rest", "Easy run"]);

  // Closing changes nothing.
  await sheet.getByRole("button", { name: "Close" }).click();
  await expect(sheet).toBeHidden();
  await page.reload();
  await expect(row).toContainText("Easy run");
  await expect(row.getByText("Off day", { exact: true })).toHaveCount(0);

  await addTo.click();
  await row.getByRole("button", { name: "Take the day off" }).click();
  await expect(lines).toHaveText(["Planned rest", "Easy run"]);
  await expect(sheet).toContainText("2 plan items to remove");
  await shot(page, "confirm-two-plan-items");

  // Planned elsewhere while the sheet is open: Confirm changes nothing and
  // the sheet lists what is there now.
  await plan(page, other, { name: "Long ride", activity_type: "ride" });
  await sheet.getByRole("button", { name: "Confirm" }).click();
  await expect(sheet.getByRole("alert")).toContainText("nothing was changed");
  // The list waits on the refused set and a second preview, slow on a busy CI runner.
  await expect(lines).toHaveText(["Planned rest", "Easy run", "Long ride"], { timeout: 15_000 });
  await expect(sheet).toContainText("3 plan items to remove");
  await expect(row).toContainText("Easy run");
  await shot(page, "confirm-refreshed");

  await sheet.getByRole("button", { name: "Confirm" }).click();
  await expect(sheet).toBeHidden();
  await expect(row.getByText("Off day", { exact: true })).toBeVisible();
  await expect(row).not.toContainText("Easy run");
  await expect(row).not.toContainText("Long ride");
  await expect(row).not.toContainText("Open");
  await shot(page, "week-off-day");

  // Nothing is planned on an off day, so "+" offers to clear it instead.
  await addTo.click();
  await expect(row.getByRole("button", { name: "Plan a workout" })).toHaveCount(0);
  await expect(row.getByRole("button", { name: "Plan a rest day" })).toHaveCount(0);
  await shot(page, "week-clear-off-day");
  await row.getByRole("button", { name: "Cancel day off" }).click();
  await expect(row.getByText("Off day", { exact: true })).toHaveCount(0);
  // Clearing brings back nothing that was removed.
  await expect(row).not.toContainText("Easy run");
  await page.close();
});

test("Season: a habit's recent record marks the off day", async ({ browser }) => {
  const page = await freshUser(browser);
  await seed(page);
  await page.goto("/season");
  await openSystems(page);
  const record = page.getByRole("img", { name: /^Last 7 days: / }).first();
  const yesterday = new Date(`${plus(today, -1)}T12:00:00Z`).toLocaleDateString("en-US", {
    timeZone: "UTC",
    weekday: "short",
  });
  await expect(record).toHaveAccessibleName(new RegExp(`${yesterday} off`));
  await expect(page.getByRole("list", { name: "Key to the marks" }).first()).toContainText(
    "Off day",
  );
  await record.scrollIntoViewIfNeeded();
  await shot(page, "season-off-mark");
  await page.close();
});

test("Weekly off days: You sets them through the sheet, and Today trains on one anyway", async ({
  browser,
}) => {
  const page = await freshUser(browser);
  await seed(page);
  const tomorrow = plus(today, 1);
  const named = (iso: string) =>
    new Date(`${iso}T12:00:00Z`).toLocaleDateString("en-US", { timeZone: "UTC", weekday: "long" });
  const dated = (iso: string) => {
    const d = new Date(`${iso}T12:00:00Z`);
    const part = (o: Intl.DateTimeFormatOptions) =>
      d.toLocaleDateString("en-GB", { timeZone: "UTC", ...o });
    return `${part({ weekday: "short" })} ${d.getUTCDate()} ${part({ month: "short" })}`;
  };
  await plan(page, tomorrow, { name: "Easy run", activity_type: "run" });
  await page.clock.setFixedTime(at(8));

  await page.goto("/you");
  const row = page.getByRole("link", { name: /^Off days/ });
  await expect(row).toContainText("None");
  await row.click();
  await expect(page.getByRole("heading", { name: "Off days", level: 1 })).toBeVisible();

  // Today has nothing planned, so its weekday is set at once.
  await page.getByRole("button", { name: named(today) }).click();
  await expect(page.getByRole("button", { name: named(today) })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await expect(page.getByText(`Every ${named(today)}`, { exact: true })).toBeVisible();
  await expect(page.getByRole("dialog")).toHaveCount(0);

  // Tomorrow's run is listed, dated, before its weekday is set.
  await page.getByRole("button", { name: named(tomorrow) }).click();
  const sheet = page.getByRole("dialog");
  await expect(sheet).toContainText(`Easy run · ${dated(tomorrow)}`);
  await expect(sheet).toContainText("1 plan item to remove");
  await shot(page, "weekly-off-days-sheet");
  await sheet.getByRole("button", { name: "Confirm" }).click();
  await expect(sheet).toHaveCount(0);
  const both = [today, tomorrow]
    .map((d) => [(new Date(`${d}T12:00:00Z`).getUTCDay() + 6) % 7, named(d)] as const)
    .sort((a, b) => a[0] - b[0])
    .map(([, n]) => n);
  await expect(page.getByText(`Every ${both[0]} and ${both[1]}`, { exact: true })).toBeVisible();
  await shot(page, "weekly-off-days");

  // Today reads as a weekly off day; training anyway makes just today open.
  await page.goto("/today");
  const today_ = page.getByRole("region", { name: "Today's plan" });
  const card = today_.getByRole("article", { name: "Off day" });
  await expect(card).toContainText(`Every ${named(today)} is set aside from the season.`);
  await shot(page, "today-weekly-off-day");
  await card.getByRole("button", { name: "Train today anyway" }).click();
  await expect(today_).toContainText("An open day");

  // Week: tomorrow is off and its run is gone, when it falls in this week.
  if (weekday(today) < 6) {
    await page.goto("/week");
    const days = page.getByRole("region", { name: /^Days, / });
    const next = days.locator(":scope > ul > li").nth(weekday(tomorrow));
    await expect(next.getByText("Off day", { exact: true })).toBeVisible();
    await expect(next).not.toContainText("Easy run");
    await next.getByRole("button", { name: `Add to ${long(tomorrow)}` }).click();
    await expect(next.getByRole("button", { name: "Train this day anyway" })).toBeVisible();
  }
  await page.close();
});
