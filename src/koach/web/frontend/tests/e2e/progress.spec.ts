import { type Browser, type Page, expect, test } from "@playwright/test";
import { signInAs } from "./keycloak";
import { openSystems } from "./season";

// Habit progress and the recent record on Season (T17, UI-4, SEA-11), from
// entries recorded through the API with synthetic data only.

const zone = "America/New_York";

function isoIn(days: number): string {
  const now = new Date(Date.now() + days * 86_400_000);
  return new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(now);
}

// On a phone, the habit card at the top of the view, so the dock covers
// nothing in it; a desktop shows the whole screen.
async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  if (test.info().project.name === "phone") {
    await page
      .getByRole("article", { name: "Body weight 75 to 78 kg" })
      .evaluate((card) => card.scrollIntoView({ block: "start" }));
  } else {
    await page.evaluate(() => window.scrollTo(0, 0));
  }
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-${name}.png`),
    animations: "disabled",
  });
}

async function newPage(browser: Browser) {
  return browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: zone,
    locale: "en-US",
  });
}

// Each run starts its synthetic User from nothing, as season.spec.ts does.
async function freshUser(browser: Browser): Promise<Page> {
  const user = `progress-${test.info().project.name}`;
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

async function api(page: Page, method: "post" | "put", path: string, data: object) {
  const origin = new URL(page.url()).origin;
  const response = await page.request[method](path, { data, headers: { Origin: origin } });
  expect(response.ok(), await response.text()).toBe(true);
  return response.json();
}

test("Season: each habit's progress and recent record from the log", async ({ browser }) => {
  const page = await freshUser(browser);
  const today = isoIn(0);
  const yesterday = isoIn(-1);
  const season = await api(page, "post", "/api/seasons", {
    id: crypto.randomUUID(),
    name: "Winter strength",
    starts_on: isoIn(-30),
    current: true,
  });
  const goal = await api(page, "post", "/api/goals", {
    id: crypto.randomUUID(),
    season_id: season.id,
    title: "Body weight 75 to 78 kg",
    started_on: isoIn(-30),
    kind: "keep",
    reads: "body_weight",
    direction: "between",
    threshold: "75",
    threshold_high: "78",
    load_unit: "kg",
    first_system: { id: crypto.randomUUID(), title: "Weekday eating" },
  });
  const system = goal.system.id;
  const habit = (fields: object) =>
    api(page, "post", "/api/habits", {
      id: crypto.randomUUID(),
      system_id: system,
      started_on: isoIn(-30),
      period: "day",
      ...fields,
    });
  await habit({
    title: "Steps",
    measure: "amount",
    matcher: "measurement",
    measurement_kind: "steps",
    target: { value: "8000", direction: "at_least" },
  });
  await habit({
    title: "Calories",
    measure: "amount",
    matcher: "nutrient",
    nutrient: "calories",
    target: { value: "2200", direction: "about", tolerance: "150" },
  });
  await habit({
    title: "Vegetables",
    measure: "amount",
    matcher: "food_label",
    food_label: "vegetable",
  });
  await habit({
    title: "Ultra-processed",
    measure: "amount",
    matcher: "food_label",
    food_label: "ultra_processed",
    target: { value: "1", direction: "at_most" },
  });
  const alcohol = await habit({ title: "Alcohol-free", measure: "check_in" });

  const steps = (day: string, value: string) =>
    api(page, "post", "/api/measurements", {
      id: crypto.randomUUID(),
      kind: "steps",
      local_date: day,
      value: { value, unit: "count" },
    });
  await steps(yesterday, "9000");
  await steps(today, "4100");
  await api(page, "post", "/api/meals", {
    id: crypto.randomUUID(),
    local_date: today,
    portions: [
      { food: "Broccoli", calories: "50", labels: ["vegetable"] },
      { food: "Lentils", calories: "200", labels: ["vegetable", "legume"] },
      { food: "Crisps", calories: "300", labels: ["ultra_processed"] },
      { food: "Cookie", calories: "150", labels: ["ultra_processed"] },
    ],
  });
  await api(page, "post", "/api/meals", {
    id: crypto.randomUUID(),
    local_date: today,
    totals: { calories: "600" },
  });
  await api(page, "post", "/api/drinks", { id: crypto.randomUUID(), local_date: today });
  await api(page, "put", `/api/habits/${alcohol.habit.id}/check-ins/${yesterday}`, {
    id: crypto.randomUUID(),
    answer: false,
  });

  // Requests per screen: Season makes a fixed set of reads, one each, however
  // many habits it shows (no N+1 on Neon).
  const reads: string[] = [];
  page.on("request", (r) => {
    const url = new URL(r.url());
    if (url.pathname.startsWith("/api/")) reads.push(`${r.method()} ${url.pathname}`);
  });
  await page.getByRole("link", { name: "Season" }).first().click();
  await openSystems(page);
  const row = (title: string) =>
    page
      .getByRole("list", { name: /^Habits of / })
      .getByRole("listitem")
      .filter({ has: page.getByRole("button", { name: new RegExp(`^${title}`) }) });
  await expect(row("Steps")).toContainText("4,100 of 8,000");
  await expect(row("Calories")).toContainText("1,300+ of about 2,200 kcal");
  await expect(row("Vegetables")).toContainText("2+ portions");
  await expect(row("Ultra-processed")).toContainText("2+ of at most 1 portion");
  // Colour carries the state: honey for over, ink in progress, never red.
  await expect(row("Ultra-processed").locator(".text-honey")).toHaveCount(1);
  await expect(row("Calories").locator(".text-ink")).toHaveCount(1);
  // The sentence for screen readers names the gap.
  await expect(row("Calories")).toContainText(
    "1,300 kcal so far, 1 drink without calories; target about 2,200 ± 150 · In progress",
  );
  // The record in words: yesterday reached, today recorded so far.
  const record = row("Steps").getByRole("img");
  await expect(record).toHaveAttribute("aria-label", /reached, \w+ recorded, not reached$/);
  await expect(row("Alcohol-free").getByRole("img")).toHaveAttribute(
    "aria-label",
    /recorded, not reached, \w+ not recorded$/,
  );
  await expect(page.getByRole("list", { name: "Key to the marks" }).first()).toBeVisible();
  await page.waitForLoadState("networkidle");
  expect(reads.sort()).toEqual(
    [
      "GET /api/goal-series",
      "GET /api/goal-status",
      "GET /api/profile",
      "GET /api/progress",
      "GET /api/progression-rules",
      "GET /api/seasons",
      "GET /api/seasons/current",
      // The sessions that served each goal this week (T75).
      "GET /api/training-sessions",
    ].sort(),
  );
  await shot(page, "progress");

  // A check-in answered from the row refreshes its record.
  await row("Alcohol-free").getByRole("button", { name: "Yes", exact: true }).click();
  await expect(row("Alcohol-free").getByRole("img")).toHaveAttribute("aria-label", /reached$/);
  await shot(page, "progress-answered");
});
