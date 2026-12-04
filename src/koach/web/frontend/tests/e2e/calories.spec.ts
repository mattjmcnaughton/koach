import { type Browser, type Locator, type Page, expect, test } from "@playwright/test";
import { signInAs } from "./keycloak";

// The rest of the profile, maintenance calories, the suggested target and Adopt
// in You (T44, ACC-3, ACC-5, ACC-6), with synthetic data only. Expected numbers
// are worked out by hand in R2 TDD 5.1: male, 35, 180 cm, 80 kg, moderately
// active is 1,755 × 1.55 = 2,720.25 → 2,700; with −500, 2,200. The birth date is
// chosen relative to today so the age is 35 on any day.

const zone = "America/New_York";
const today = new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(new Date());
// 36 years ago tomorrow: 35 today, whatever today is.
const [y, m, d] = today.split("-").map(Number);
const birthDate = new Date(Date.UTC(y - 36, m - 1, d + 1)).toISOString().slice(0, 10);

async function newPage(browser: Browser) {
  return browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: zone,
    locale: "en-US",
  });
}

async function freshUser(browser: Browser): Promise<Page> {
  const user = `calories-${test.info().project.name}`;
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

// Centred on what the state is about, so the Tell Koach dock never hides it.
async function shot(page: Page, name: string, locator: Locator) {
  await page.evaluate(() => document.fonts.ready);
  await locator.evaluate((el) => el.scrollIntoView({ block: "center" }));
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-${name}.png`),
    animations: "disabled",
  });
}

async function calorieHabit(page: Page) {
  const season = await api(page, "post", "/api/seasons", {
    id: crypto.randomUUID(),
    name: "Winter cut",
    starts_on: today,
    current: true,
  });
  const goal = await api(page, "post", "/api/goals", {
    id: crypto.randomUUID(),
    season_id: season.id,
    title: "Body weight 75 to 78 kg",
    started_on: today,
    kind: "keep",
    reads: "body_weight",
    direction: "between",
    threshold: "75",
    threshold_high: "78",
    load_unit: "kg",
    first_system: { id: crypto.randomUUID(), title: "Weekday eating" },
  });
  await api(page, "post", "/api/habits", {
    id: crypto.randomUUID(),
    system_id: goal.system.id,
    title: "Calories",
    started_on: today,
    period: "day",
    measure: "amount",
    matcher: "nutrient",
    nutrient: "calories",
    target: null,
  });
}

test("You names what the estimate needs, then shows it and adopts it", async ({ browser }) => {
  const page = await freshUser(browser);
  await api(page, "patch", "/api/profile", { time_zone: zone, units: "us" });
  await calorieHabit(page);
  await page.goto("/you");
  // The Calories row opens Profile and calories, whose one Save keeps the inputs.
  await expect(page.getByRole("link", { name: /Calories/ })).toContainText("Needs your profile");
  await expect(page.getByRole("link", { name: /Profile/ })).toContainText("US units");
  await page.getByRole("link", { name: /Calories/ }).click();
  await expect(page).toHaveURL(/\/you\/profile#calories$/);
  const calories = page.getByRole("region", { name: "Calories" });
  await expect(calories).toBeInViewport();

  // Profile filled in through the form, height in feet and inches; no weigh-in yet.
  await page.getByLabel("Birth date").fill(birthDate);
  // 10 ft is above 300 cm: Koach refuses it and names the height.
  await page.getByLabel("Height, feet").fill("10");
  await page.getByLabel("Height, inches").fill("0");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("alert")).toHaveText(/A height is above 0 and below 300 cm/);
  await page.getByLabel("Height, feet").fill("5");
  await page.getByLabel("Height, inches").fill("11");
  await page.getByRole("radio", { name: "Male", exact: true }).check();
  await page.getByLabel("Activity level").selectOption("moderately_active");
  await page.getByLabel("Calorie aim").fill("−500");
  await page.getByRole("button", { name: /Save/ }).click();
  await expect(page.getByText("Saved.")).toBeVisible();
  const profile = await (await page.request.get("/api/profile")).json();
  expect(profile.height_cm).toBe("180.34");
  await expect(calories.getByText("A weight is needed")).toBeVisible();
  await expect(calories.getByText(/kcal a day/)).toHaveCount(0);
  await shot(page, "calories-weight-needed", calories.getByRole("list"));

  // Height to 180 cm exactly, so the numbers match the table; a weigh-in of 80 kg.
  await api(page, "patch", "/api/profile", { height: { value: "180", unit: "cm" } });
  await api(page, "post", "/api/measurements", {
    id: crypto.randomUUID(),
    kind: "body_weight",
    local_date: today,
    value: { value: "80", unit: "kg" },
  });
  await page.reload();
  await expect(calories.getByText("2,700", { exact: true })).toBeVisible();
  await expect(calories.getByText("2,200", { exact: true })).toBeVisible();
  await calories.getByText("How Koach worked it out").click();
  await expect(calories.getByText(/= 1,755 kcal/)).toBeVisible();
  await expect(calories.getByText(/2,720\.25 → 2,700 kcal/)).toBeVisible();
  await expect(calories.getByText(/2,700 − 500 ≈ 2,200 kcal/)).toBeVisible();
  await expect(calories.getByText(/about 2,200 ± 150 kcal a day from today/)).toBeVisible();
  await shot(page, "calories-calculation", calories.getByText("Your calorie aim"));

  await calories.getByRole("button", { name: "Adopt" }).click();
  await expect(calories.getByText(/Adopted\. Calories is about 2,200 ± 150 kcal/)).toBeVisible();
  await expect(calories.getByRole("button", { name: "Adopt" })).toHaveCount(0);
  await shot(page, "calories-adopted", calories.getByText("Your calorie aim"));

  // You's rows read the target, and the 80 kg weigh-in in this US profile's lb.
  await page.getByRole("link", { name: "You", exact: true }).first().click();
  await expect(page.getByRole("link", { name: /Calories/ })).toContainText(
    "Target 2,200 kcal a day",
  );
  await expect(page.getByRole("link", { name: /Body weight/ })).toContainText("176.4 lb · Today");
  await page.getByRole("link", { name: /Calories/ }).click();

  // Without a calorie aim only maintenance shows; a cold load of the link still
  // lands on the estimate once the form above it has loaded.
  await api(page, "patch", "/api/profile", { calorie_aim: null });
  await expect(page).toHaveURL(/\/you\/profile#calories$/);
  await page.reload();
  await expect(calories.getByText("2,700", { exact: true })).toBeVisible();
  await expect(calories.getByRole("heading", { name: "Calories" })).toBeInViewport();
  await expect(calories.getByText("2,700", { exact: true })).toBeVisible();
  await expect(calories.getByText("Add a calorie aim to your profile for a target.")).toBeVisible();
  await expect(calories.getByRole("button", { name: "Adopt" })).toHaveCount(0);
  await shot(page, "calories-maintenance-only", calories);
  await page.close();
});
