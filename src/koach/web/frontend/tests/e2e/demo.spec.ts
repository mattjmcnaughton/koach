import { type APIResponse, type Locator, type Page, expect, test } from "@playwright/test";
import { sameOriginPost } from "./same-origin-api";

const pauseMs = Number.parseInt(process.env.KOACH_DEMO_PAUSE_MS ?? "6000", 10);

async function pause(page: Page): Promise<void> {
  await page.waitForTimeout(pauseMs);
}

async function signIn(page: Page): Promise<void> {
  await page.goto("/login");
  await pause(page);
  await page.getByRole("link", { name: "Continue to Koach" }).click();
  await page.locator("#username").fill("owner");
  await page.locator("#password").fill("owner-dev");
  await pause(page);
  await page.locator("#kc-login").click();
  await expect(page).toHaveURL(/\/today$/);
  await pause(page);
}

async function apiPost(page: Page, path: string, data: object): Promise<APIResponse> {
  return sameOriginPost(page, path, {
    data,
  });
}

function historyRecord(page: Page, name: string): Locator {
  return page
    .getByText(name, { exact: true })
    .first()
    .locator("xpath=ancestor::li[contains(@class, 'history-record')][1]");
}

async function expectNoHorizontalOverflow(page: Page): Promise<void> {
  const widths = await page.evaluate(() => ({
    client: document.documentElement.clientWidth,
    scroll: document.documentElement.scrollWidth,
  }));
  expect(widths.scroll).toBeLessThanOrEqual(widths.client);
}

test("record the complete synthetic season-training walkthrough", async ({ page }) => {
  await signIn(page);
  expect(await page.evaluate(() => Intl.DateTimeFormat().resolvedOptions().timeZone)).toBe(
    "America/Los_Angeles",
  );

  await page.evaluate(() => {
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
  });
  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Koach home")).toBeFocused();

  await page.getByRole("link", { name: "Seasons" }).click();
  await page.getByLabel("Season name").fill("2026 Q3");
  await page.getByLabel("Start date").fill("2026-07-01");
  await page.getByLabel("End date (optional)").fill("2026-09-30");
  await page.getByRole("button", { name: "Create season" }).click();
  await page.getByRole("link", { name: "2026 Q3" }).click();
  await page.getByLabel("Goal", { exact: true }).fill("Cut out alcohol");
  await page
    .getByLabel("Strategy (optional)")
    .fill("Make an alcohol-free drink the default at home.");
  await page.getByRole("button", { name: "Add goal" }).click();
  await page.getByLabel("Goal", { exact: true }).fill("Start cycling");
  await page
    .getByLabel("Strategy (optional)")
    .fill("Build consistency through short, accessible rides.");
  await page.getByRole("button", { name: "Add goal" }).click();
  await page.getByRole("button", { name: "Make current" }).click();
  await expect(page.getByText("Current season", { exact: true })).toBeVisible();
  await pause(page);

  const seasonId = page.url().split("/").at(-1);
  expect(seasonId).toBeTruthy();
  await page.getByRole("link", { name: "Templates" }).click();
  await page.getByRole("link", { name: "New template" }).click();
  await page.getByLabel("Template name").fill("Strength A");
  await page.getByLabel("Exercise 1 name").fill("Squat");
  await page.getByLabel("Exercise 1 set 1 reps").fill("5");
  await page.getByLabel("Exercise 1 set 1 load").fill("100.500");
  await page.getByLabel("Exercise 1 set 1 unit").selectOption("lb");
  await page.getByLabel("Exercise 1 set 1 basis").selectOption("total");
  await page.getByRole("button", { name: "Save template" }).click();
  await expect(page.getByRole("heading", { name: "Strength A" })).toBeVisible();
  await expect(page.getByText("Squat")).toBeVisible();
  await pause(page);

  await page.getByRole("link", { name: "Week", exact: true }).click();
  const weekResponse = await page.request.get("/api/v1/week");
  expect(weekResponse.status()).toBe(200);
  const dates = ((await weekResponse.json()) as { days: Array<{ date: string }> }).days.map(
    (day) => day.date,
  );
  const [plannedOn, performedOn, replacementOn] = dates;

  await page.getByRole("button", { name: `Plan ${plannedOn}` }).click();
  await page.getByLabel("Workout template").selectOption({ label: "Strength A" });
  await page.getByRole("button", { name: "Add to schedule" }).click();
  await page.getByRole("button", { name: `Plan ${performedOn}` }).click();
  await page.getByLabel("Mark planned rest").check();
  await page.getByRole("button", { name: "Mark planned rest" }).click();
  await expect(page.getByText("Planned rest", { exact: true })).toBeVisible();
  await expect(page.getByText("Strength A", { exact: true })).toBeVisible();
  await pause(page);

  await page.getByRole("link", { name: "Today" }).click();
  const strength = page
    .getByText("Strength A", { exact: true })
    .first()
    .locator("xpath=ancestor::li[1]");
  await strength.getByRole("button", { name: "Record Strength A" }).click();
  await strength.getByRole("radio", { name: "Partly completed" }).check();
  await strength.getByLabel("Performed date").fill(performedOn);
  await strength.getByRole("button", { name: "Add actual exercise" }).click();
  await strength.getByLabel("Actual exercise 1 name").fill("Front squat");
  await strength.getByLabel("Actual exercise 1 set 1 reps").fill("4");
  await strength.getByLabel("Actual exercise 1 set 1 load").fill("80.250");
  await strength.getByLabel("Actual exercise 1 set 1 unit").selectOption("kg");
  await strength.getByLabel("Actual exercise 1 set 1 basis").selectOption("total");
  await strength.getByLabel("Note (optional)").fill("Adjusted to match the day.");
  await strength.getByRole("button", { name: "Save record" }).click();
  await expect(strength.getByText("Original target")).toBeVisible();
  await expect(strength.getByText("Recorded actual")).toBeVisible();
  await expect(strength).toContainText("100.500 lb · total");
  await expect(strength).toContainText("80.250 kg · total");
  await page.screenshot({ path: `${process.env.KOACH_SCREENSHOT_DIR}/koach-demo-today.png` });
  await pause(page);

  const replacementPlan = await apiPost(page, "/api/v1/schedule/workouts", {
    season_id: seasonId,
    planned_on: plannedOn,
    name: "Recovery run",
    activity_type: "run",
    prescription: { schema_version: 1, duration_minutes: 30 },
  });
  expect(replacementPlan.status()).toBe(201);
  const replacementPlanId = ((await replacementPlan.json()) as { id: string }).id;
  expect(
    (
      await apiPost(page, `/api/v1/schedule/workouts/${replacementPlanId}/record`, {
        outcome: "replaced",
        session_id: crypto.randomUUID(),
        performed_on: replacementOn,
        actual_name: "Café ride",
        actual_activity_type: "ride",
        performance: {
          schema_version: 1,
          duration_minutes: 35,
          distance: { value: "9.750", unit: "mi" },
        },
        note: "Rode with a friend instead.",
      })
    ).status(),
  ).toBe(200);
  expect(
    (
      await apiPost(page, "/api/v1/training/sessions", {
        session_id: crypto.randomUUID(),
        season_id: seasonId,
        performed_on: performedOn,
        name: "Rest day walk",
        activity_type: "walk",
        performance: {
          schema_version: 1,
          distance: { value: "2.250", unit: "mi" },
        },
        note: "Easy evening walk.",
      })
    ).status(),
  ).toBe(201);

  await page.getByRole("link", { name: "Week", exact: true }).click();
  await page.reload();
  const restDay = page
    .getByRole("button", { name: `Plan ${performedOn}` })
    .locator("xpath=ancestor::li[1]");
  await expect(restDay).toContainText("Planned rest");
  await expect(restDay).toContainText("Rest day walk");
  await pause(page);

  await page.getByRole("link", { name: "History", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Training history" })).toBeVisible();
  await expect(page.getByText("Strength A", { exact: true })).toBeVisible();
  await expect(page.getByText("Recovery run", { exact: true })).toBeVisible();
  await expect(page.getByText("Café ride", { exact: false })).toBeVisible();
  await expect(page.getByText("Rest day walk", { exact: true })).toBeVisible();
  await pause(page);

  const record = historyRecord(page, "Strength A");
  await record.getByRole("button", { name: "Edit Strength A" }).click();
  await record.getByLabel("Actual exercise 1 set 1 load").fill("82.500");
  await record.getByLabel("Note (optional)").fill("Corrected after checking my notes.");
  await record.getByRole("button", { name: "Save correction" }).click();
  await expect(record).toContainText("82.500 kg · total");
  await expect(record).toContainText("Corrected after checking my notes.");
  await pause(page);

  await page.reload();
  await expect(historyRecord(page, "Strength A")).toContainText("82.500 kg · total");
  await expect(historyRecord(page, "Recovery run")).toContainText("Café ride · ride");
  await expectNoHorizontalOverflow(page);
  await page.screenshot({ path: `${process.env.KOACH_SCREENSHOT_DIR}/koach-demo-history.png` });
  await pause(page);
});
