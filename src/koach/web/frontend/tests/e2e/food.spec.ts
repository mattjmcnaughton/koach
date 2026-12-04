import { type Page, expect, test } from "@playwright/test";
import { landsOnToday, signInAs } from "./keycloak";
import { addToToday } from "./koach";

// Synthetic data only (constitution 5.6). Each project records into its own
// synthetic User, so the phone and desktop runs never race.

async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-${name}.png`),
    animations: "disabled",
  });
}

function today(): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York" }).format(new Date());
}

async function signInFresh(page: Page) {
  await signInAs(page, `food-${test.info().project.name}`);
  await landsOnToday(page);
  const origin = new URL(page.url()).origin;
  const headers = { Origin: origin };
  const reset = await page.request.patch("/api/profile", {
    data: { time_zone: "America/New_York", units: "us" },
    headers,
  });
  expect(reset.ok()).toBe(true);
  // A run stopped early leaves rows behind; start from an empty day and no usual meals.
  const day = today();
  const entries = await page.request.get(`/api/entries?from=${day}&to=${day}`);
  for (const entry of (await entries.json()).entries) {
    await page.request.delete(`/api/entries/${entry.id}`, { headers });
  }
  const usual = await page.request.get("/api/usual-meals");
  for (const meal of (await usual.json()).usual_meals) {
    await page.request.delete(`/api/usual-meals/${meal.id}`, { headers });
  }
  await page.reload();
  await expect(page.getByText("Nothing recorded yet today.")).toBeVisible();
}

test("Today records meals with portions or totals, drinks and usual meals", async ({ browser }) => {
  const page = await browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: "America/New_York",
    locale: "en-US",
  });
  await signInFresh(page);
  const log = page.getByRole("region", { name: "Today's log" });

  // A meal with two portions and food labels, remembered as a usual meal.
  // The meal sheet opens on what was eaten, the time as Now, and Save; portions
  // and nutrition are one tap down (mock 2).
  await log.getByRole("button", { name: "Log a meal" }).click();
  const sheet = page.getByRole("dialog", { name: "Add a meal" });
  await sheet.getByLabel("What did you eat?").fill("Weekday oats");
  await sheet.getByRole("button", { name: /^Now · / }).click();
  await sheet.getByLabel("Time").fill("07:45");
  await sheet.getByRole("button", { name: "Add portions and nutrition" }).click();
  await sheet.getByLabel("Food of portion 1").fill("Rolled oats");
  await sheet.getByLabel("Amount of Rolled oats").fill("½ cup dry");
  await sheet.getByLabel("Calories in Rolled oats").fill("150");
  await sheet.getByLabel("Protein in Rolled oats").fill("5");
  await sheet.getByLabel("Carbs in Rolled oats").fill("27");
  await sheet.getByLabel("Fat in Rolled oats", { exact: true }).fill("3");
  await sheet
    .getByRole("group", { name: "Food labels for Rolled oats" })
    .getByRole("button", { name: "Whole grain" })
    .click();
  await sheet.getByRole("button", { name: "Add portion" }).click();
  await sheet.getByLabel("Food of portion 2").fill("Mixed berries");
  await sheet.getByLabel("Amount of Mixed berries").fill("½ cup");
  await sheet.getByLabel("Calories in Mixed berries").fill("40");
  await sheet
    .getByRole("group", { name: "Food labels for Mixed berries" })
    .getByRole("button", { name: "Fruit" })
    .click();
  await sheet.getByLabel("Remember as a usual meal").check();
  await shot(page, "food-meal-sheet");
  await sheet.getByRole("button", { name: "Save" }).click();
  await expect(sheet).toBeHidden();
  // 150 + 40 kcal; protein known for one portion of two, so 5+.
  await expect(log.getByText("190 kcal · 5+ g protein · 2 portions")).toBeVisible();

  // Totals only.
  await log.getByRole("button", { name: "Log a meal" }).click();
  const totals = page.getByRole("dialog", { name: "Add a meal" });
  await totals.getByLabel("What did you eat?").fill("Dinner out");
  await totals.getByRole("button", { name: /^Now · / }).click();
  await totals.getByLabel("Time").fill("19:30");
  await totals.getByRole("button", { name: "Add portions and nutrition" }).click();
  await totals.getByRole("button", { name: "Totals only" }).click();
  await totals.getByLabel("kcal", { exact: true }).fill("800");
  await totals.getByRole("button", { name: "Save" }).click();
  await expect(totals).toBeHidden();
  await expect(log.getByText("800 kcal · totals only")).toBeVisible();

  // A drink with no calories: shown without them, never as 0.
  await addToToday(page, "Log a drink");
  const drink = page.getByRole("dialog", { name: "Add a drink" });
  await drink.getByLabel("What").fill("Iced oat latte");
  await drink.getByLabel("Time").fill("14:15");
  await drink.getByLabel("Amount (fl oz)").fill("12");
  await drink.getByRole("button", { name: "Save" }).click();
  await expect(drink).toBeHidden();
  await expect(log.getByText("12 fl oz", { exact: true })).toBeVisible();

  // The usual meal is a one-tap chip atop the meal sheet that records its portions.
  await log.getByRole("button", { name: "Log a meal" }).click();
  const chip = page
    .getByRole("dialog", { name: "Add a meal" })
    .getByRole("button", { name: /^Record Weekday oats/ });
  await expect(chip).toBeVisible();
  await chip.click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(log.getByText("190 kcal · 5+ g protein · 2 portions")).toHaveCount(2);
  await shot(page, "food-today");

  // An invalid number keeps what was typed.
  await addToToday(page, "Log a drink");
  const bad = page.getByRole("dialog", { name: "Add a drink" });
  await bad.getByLabel("What").fill("Water");
  await bad.getByLabel("Calories (kcal)").fill("-5");
  await bad.getByRole("button", { name: "Save" }).click();
  await expect(bad.getByRole("alert")).toHaveText("Enter amounts of 0 or more.");
  await expect(bad.getByLabel("What")).toHaveValue("Water");
  await shot(page, "food-invalid");
  await bad.getByRole("button", { name: "Close" }).click();

  // Editing the meal changes its portions; deleting removes it.
  await log.getByRole("button", { name: /Dinner out/ }).click();
  const edit = page.getByRole("dialog", { name: "Edit meal" });
  await edit.getByLabel("kcal", { exact: true }).fill("750");
  await edit.getByRole("button", { name: "Save" }).click();
  await expect(edit).toBeHidden();
  await expect(log.getByText("750 kcal · totals only")).toBeVisible();
  await log.getByRole("button", { name: /Dinner out/ }).click();
  await page
    .getByRole("dialog", { name: "Edit meal" })
    .getByRole("button", { name: "Delete" })
    .click();
  await expect(log.getByText("750 kcal · totals only")).toHaveCount(0);

  // You lists the usual meal; editing it leaves meals already recorded alone.
  await page.goto("/you");
  await page.getByRole("link", { name: /Usual meals/ }).click();
  const usual = page.getByRole("region", { name: "Usual meals" });
  await expect(usual.getByText("Rolled oats, Mixed berries")).toBeVisible();
  await shot(page, "food-usual-meals");
  await usual.getByRole("button", { name: /Weekday oats/ }).click();
  const usualSheet = page.getByRole("dialog", { name: "Edit usual meal" });
  // A saved portion folds its nutrients under its summary line.
  await usualSheet
    .getByRole("group", { name: "Portion 1" })
    .getByRole("button", { expanded: false })
    .click();
  await usualSheet.getByLabel("Calories in Rolled oats").fill("160");
  await shot(page, "food-usual-meal-sheet");
  await usualSheet.getByRole("button", { name: "Save" }).click();
  await expect(usualSheet).toBeHidden();
  await expect(usual.getByText("200 kcal")).toBeVisible();
  await page.goto("/today");
  await expect(log.getByText("190 kcal · 5+ g protein · 2 portions")).toHaveCount(2);
  await page.close();
});
