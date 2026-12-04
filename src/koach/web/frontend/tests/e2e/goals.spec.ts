import { type Browser, type Page, expect, test } from "@playwright/test";
import { signInAs } from "./keycloak";
import { closeGoal, openGoal } from "./season";

// Goal status, weekly marks and goal values on Season (T18, SEA-2c to SEA-2g,
// UI-4), from values and weigh-ins recorded through the API, synthetic only.

const zone = "America/New_York";

function isoIn(days: number): string {
  const now = new Date(Date.now() + days * 86_400_000);
  return new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(now);
}

function short(iso: string): string {
  return new Date(`${iso}T12:00:00`).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
  });
}

async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  await page.evaluate(() => window.scrollTo(0, 0));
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
  const user = `goals-${test.info().project.name}`;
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

test("Season: each goal's status, a keep goal's weeks, and Add value", async ({ browser }) => {
  const page = await freshUser(browser);
  await api(page, "patch", "/api/profile", { units: "metric" });
  const started = isoIn(-30);
  const season = await api(page, "post", "/api/seasons", {
    id: crypto.randomUUID(),
    name: "Winter strength",
    starts_on: started,
    current: true,
  });
  const goal = (fields: object) =>
    api(page, "post", "/api/goals", {
      id: crypto.randomUUID(),
      season_id: season.id,
      started_on: started,
      first_system: { id: crypto.randomUUID(), title: "Three runs a week" },
      ...fields,
    });
  const fiveK = await goal({
    title: "5 km in 25 minutes",
    identity: "someone who runs",
    kind: "reach",
    reads: "goal_values",
    unit: "min",
    direction: "at_most",
    threshold: "25",
  });
  await goal({
    title: "Body weight 75 to 78 kg",
    kind: "keep",
    reads: "body_weight",
    direction: "between",
    threshold: "75",
    threshold_high: "78",
    load_unit: "kg",
  });
  await goal({
    title: "Waist at most 86 cm",
    kind: "keep",
    reads: "goal_values",
    unit: "cm",
    direction: "at_most",
    threshold: "86",
  });

  const value = (day: string, v: string) =>
    api(page, "post", "/api/goal-values", {
      id: crypto.randomUUID(),
      goal_id: fiveK.goal.id,
      on_date: day,
      value: v,
    });
  await value(isoIn(-20), "26.5");
  await value(isoIn(-6), "25.4");
  for (const [days, kg] of [
    [-24, "76.8"],
    [-10, "78.6"],
    // Today, so the latest weigh-in is in this week whatever the weekday.
    [0, "77.4"],
  ] as const) {
    await api(page, "post", "/api/measurements", {
      id: crypto.randomUUID(),
      kind: "body_weight",
      local_date: isoIn(days),
      value: { value: kg, unit: "kg" },
    });
  }

  await page.getByRole("link", { name: "Season" }).first().click();
  const card = (title: string) => page.getByRole("article", { name: title, exact: true });
  // Each card leads with its number and the gap left (mock 4).
  await expect(card("5 km in 25 minutes")).toContainText("25.4 min best · 0.4 min to go");
  await expect(card("Body weight 75 to 78 kg")).toContainText(
    `77.4 kg holding · ${short(isoIn(0))}`,
  );
  await expect(card("Waist at most 86 cm")).toContainText("— no values");
  // Colour carries the state: pine for holding, faint for not known.
  await expect(
    card("Body weight 75 to 78 kg").getByText("77.4 kg", { exact: true }).first(),
  ).toHaveClass(/text-pine-strong/);
  await expect(card("Waist at most 86 cm").getByText("—", { exact: true })).toHaveClass(
    /text-faint/,
  );
  // A goal that reads body weight has no Add value: the log supplies it.
  await expect(
    card("Body weight 75 to 78 kg").getByRole("button", { name: /Add value/ }),
  ).toHaveCount(0);
  await shot(page, "goals");
  // The goal's detail says the state in words, and its weeks oldest first.
  const steady = await openGoal(page, "Body weight 75 to 78 kg");
  await expect(steady.getByText(`Holding · 77.4 kg on ${short(isoIn(0))}`)).toHaveClass(
    /text-pine-strong/,
  );
  await expect(steady.getByRole("img")).toHaveAttribute(
    "aria-label",
    /^Last \d weeks: week of .+ held$/,
  );
  await closeGoal(page, "Body weight 75 to 78 kg");
  await expect((await openGoal(page, "Waist at most 86 cm")).getByText("Not known")).toHaveClass(
    /text-faint/,
  );
  await closeGoal(page, "Waist at most 86 cm");

  // Add value: the sheet says a date with a value is replaced. It sits in the
  // goal's detail, and on its card on a phone.
  const addValue = async () =>
    (await openGoal(page, "5 km in 25 minutes"))
      .getByRole("button", { name: "Add value for 5 km in 25 minutes" })
      .click();
  await addValue();
  const sheet = page.getByRole("dialog", { name: "Add value" });
  await expect(sheet.getByRole("button", { name: new RegExp(short(isoIn(-6))) })).toBeVisible();
  await sheet.getByLabel("Date").fill(isoIn(-6));
  await expect(sheet).toContainText("has a value. Saving replaces it.");
  await sheet.getByLabel("Date").fill(isoIn(0));
  await sheet.getByLabel("Value (min)").fill("24.8");
  await shot(page, "goals-add-value");
  await sheet.getByRole("button", { name: "Save" }).click();
  await expect(sheet).toHaveCount(0);
  await expect(card("5 km in 25 minutes")).toContainText(`reached ${short(isoIn(0))}`);
  await shot(page, "goals-reached");

  // Deleting the value that reached it returns it to not yet.
  await addValue();
  await page
    .getByRole("dialog", { name: "Add value" })
    .getByRole("button", { name: new RegExp(short(isoIn(0))) })
    .click();
  const edit = page.getByRole("dialog", { name: "Edit value" });
  await edit.getByRole("button", { name: "Delete" }).click();
  await expect(edit).toHaveCount(0);
  await expect(card("5 km in 25 minutes")).toContainText("25.4 min best · 0.4 min to go");
});
