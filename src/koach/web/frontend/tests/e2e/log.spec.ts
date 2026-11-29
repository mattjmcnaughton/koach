import { type Page, expect, test } from "@playwright/test";
import { landsOnToday, signInAs } from "./keycloak";

async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-${name}.png`),
    // Finish colour transitions, which headless Chromium may leave midway.
    animations: "disabled",
  });
}

// Each project records into its own synthetic User's log, so the two never race.
async function signInFresh(page: Page) {
  await signInAs(page, `log-${test.info().project.name}`);
  await landsOnToday(page);
  const origin = new URL(page.url()).origin;
  const reset = await page.request.patch("/api/profile", {
    data: { time_zone: "America/New_York", units: "us" },
    headers: { Origin: origin },
  });
  expect(reset.ok()).toBe(true);
  // A run stopped early leaves entries behind; start every run from an empty day.
  for (const day of await todaysEntries(page)) {
    await page.request.delete(`/api/entries/${day.id}`, { headers: { Origin: origin } });
  }
  await page.reload();
  await expect(page.getByText("Nothing recorded yet today.")).toBeVisible();
}

async function todaysEntries(page: Page): Promise<{ id: string }[]> {
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York" }).format(
    new Date(),
  );
  const response = await page.request.get(`/api/entries?from=${today}&to=${today}`);
  expect(response.ok()).toBe(true);
  return (await response.json()).entries;
}

async function add(page: Page, kind: string, value: string, time?: string) {
  await page.getByRole("button", { name: "Add to today's log" }).click();
  await page.getByRole("button", { name: "Measurement", exact: true }).click();
  const sheet = page.getByRole("dialog", { name: "Add a measurement" });
  await sheet.getByRole("radio", { name: kind }).check();
  await sheet.locator("#measurement-value").fill(value);
  if (time) await sheet.getByLabel("Time").fill(time);
  await sheet.getByRole("button", { name: "Save" }).click();
  await expect(sheet).toBeHidden();
}

test("Today's log records, replaces, edits and deletes measurements", async ({ browser }) => {
  const page = await browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: "America/New_York",
    locale: "en-US",
  });
  await signInFresh(page);
  await shot(page, "today-log-empty");

  await page.getByRole("button", { name: "Add to today's log" }).click();
  await page.getByRole("button", { name: "Measurement", exact: true }).click();
  await expect(page.getByRole("dialog", { name: "Add a measurement" })).toBeVisible();
  await page.getByRole("radio", { name: "Body weight" }).check();
  await expect(page.getByLabel("Weight in lb")).toBeVisible();
  await page.getByLabel("Weight in lb").fill("185.4");
  await page.getByLabel("Time").fill("07:10");
  await expect(page.getByRole("radio", { name: "Steps" })).not.toBeChecked();
  await shot(page, "today-log-sheet");
  await page.getByRole("button", { name: "Save" }).click();

  const log = page.getByRole("region", { name: "Today's log" });
  await expect(log.getByText("185.4 lb")).toBeVisible();

  await add(page, "Steps", "4100");
  await add(page, "Sleep", "7.5", "06:30");
  // Steps are a day's total: entering them again replaces them (LOG-5).
  await add(page, "Steps", "8,200");
  await expect(log.getByText("8,200 steps")).toBeVisible();
  await expect(log.getByText("4,100 steps")).toHaveCount(0);
  await expect(log.getByRole("listitem")).toHaveCount(3);
  // A second weigh-in the same day is kept beside the first.
  await add(page, "Body weight", "186", "19:45");
  await expect(log.getByRole("listitem")).toHaveCount(4);
  // The minimal entry: no value is "—", never 0 (constitution 1.1, 1.8).
  await page.getByRole("button", { name: "Add to today's log" }).click();
  await page.getByRole("button", { name: "Measurement", exact: true }).click();
  await page.getByRole("radio", { name: "Body weight" }).check();
  await page.getByRole("button", { name: "Save" }).click();
  await expect(log.getByText("—")).toBeVisible();
  await shot(page, "today-log");

  // Edit the evening weigh-in, then delete the empty one.
  await log.getByRole("button", { name: /186 lb/ }).click();
  const edit = page.getByRole("dialog", { name: "Body weight" });
  await expect(edit.getByLabel("Weight in lb")).toHaveValue("186");
  await edit.getByLabel("Weight in lb").fill("185.8");
  await edit.getByRole("button", { name: "Save" }).click();
  await expect(log.getByText("185.8 lb")).toBeVisible();
  await log.getByRole("button", { name: /—/ }).click();
  await page
    .getByRole("dialog", { name: "Body weight" })
    .getByRole("button", { name: "Delete" })
    .click();
  await expect(log.getByText("—")).toHaveCount(0);
  await expect(log.getByRole("listitem")).toHaveCount(4);

  // A value Koach refuses keeps what was typed and says what to enter.
  await page.getByRole("button", { name: "Add to today's log" }).click();
  await page.getByRole("button", { name: "Measurement", exact: true }).click();
  const sheet = page.getByRole("dialog", { name: "Add a measurement" });
  await sheet.getByRole("radio", { name: "Sleep" }).check();
  await sheet.locator("#measurement-value").fill("30");
  await sheet.getByRole("button", { name: "Save" }).click();
  await expect(sheet.getByRole("alert")).toHaveText("Enter hours slept, from 0 to 24.");
  await expect(sheet.locator("#measurement-value")).toHaveValue("30");
  await shot(page, "today-log-invalid");
  await sheet.getByRole("button", { name: "Cancel" }).click();

  // The answer to a save is lost after Koach stored it; the person changes the
  // value and saves again, which updates that entry instead of failing.
  await page.route(
    "**/api/measurements",
    async (route) => {
      await route.fetch();
      await route.abort("connectionreset");
    },
    { times: 1 },
  );
  await page.getByRole("button", { name: "Add to today's log" }).click();
  await page.getByRole("button", { name: "Measurement", exact: true }).click();
  const lost = page.getByRole("dialog", { name: "Add a measurement" });
  await lost.getByRole("radio", { name: "Sleep" }).check();
  await lost.locator("#measurement-value").fill("6");
  await lost.getByRole("button", { name: "Save" }).click();
  await expect(lost.getByRole("alert")).toContainText("didn't reach Koach");
  await lost.locator("#measurement-value").fill("6.5");
  await lost.getByRole("button", { name: "Save again" }).click();
  await expect(lost).toBeHidden();
  await expect(log.getByText("6.5 h")).toBeVisible();

  // Everything survives a reload, read back from the server.
  await page.reload();
  await expect(log.getByRole("listitem")).toHaveCount(4);
  expect(await todaysEntries(page)).toHaveLength(4);
  await page.close();
});
