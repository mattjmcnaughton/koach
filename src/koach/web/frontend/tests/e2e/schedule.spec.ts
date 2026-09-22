import { type Locator, type Page, expect, test } from "@playwright/test";
import { sameOriginPost } from "./same-origin-api";

async function signIn(page: Page): Promise<void> {
  await page.goto("/login");
  await page.getByRole("link", { name: "Continue to Koach" }).click();
  await page.locator("#username").fill("owner");
  await page.locator("#password").fill("owner-dev");
  await page.locator("#kc-login").click();
  await expect(page).toHaveURL(/\/today$/);
}

async function provisionSchedulePrerequisites(page: Page): Promise<void> {
  const seasonResponse = await sameOriginPost(page, "/api/v1/seasons", {
    data: { name: "W6 prior", starts_on: "2020-01-01", ends_on: null },
  });
  expect(seasonResponse.status()).toBe(201);
  const season = (await seasonResponse.json()) as { id: string };
  expect(
    (
      await sameOriginPost(page, `/api/v1/seasons/${season.id}/goals`, {
        data: {
          description: "Start cycling",
          strategy: "Build consistency through short rides.",
        },
      })
    ).status(),
  ).toBe(201);
  expect((await sameOriginPost(page, `/api/v1/seasons/${season.id}/select-current`)).status()).toBe(
    200,
  );

  expect(
    (
      await sameOriginPost(page, "/api/v1/templates", {
        data: {
          name: "Strength A",
          activity_type: "strength",
          prescription: {
            schema_version: 1,
            duration_minutes: 50,
            exercises: [
              {
                name: "Squat",
                sets: [
                  {
                    reps: 5,
                    load: { value: "100.500", unit: "lb", basis: "per_hand" },
                  },
                  {
                    reps: 8,
                    load: { value: "80.250", unit: "kg", basis: "total" },
                  },
                ],
              },
            ],
          },
        },
      })
    ).status(),
  ).toBe(201);
  expect(
    (
      await sameOriginPost(page, "/api/v1/templates", {
        data: {
          name: "Easy ride",
          activity_type: "ride",
          prescription: {
            schema_version: 1,
            duration_minutes: 45,
            distance: { value: "12.250", unit: "mi" },
          },
        },
      })
    ).status(),
  ).toBe(201);
}

async function expectNoHorizontalOverflow(page: Page): Promise<void> {
  const widths = await page.evaluate(() => ({
    client: document.documentElement.clientWidth,
    scroll: document.documentElement.scrollWidth,
  }));
  expect(widths.scroll).toBeLessThanOrEqual(widths.client);
}

async function expectVisibleFocus(control: Locator): Promise<void> {
  await expect(control).toBeFocused();
  const outline = await control.evaluate((element) => {
    const style = getComputedStyle(element);
    return { style: style.outlineStyle, width: style.outlineWidth };
  });
  expect(outline.style).not.toBe("none");
  expect(outline.width).not.toBe("0px");
}

async function openPlanner(page: Page, date: string): Promise<void> {
  await page.getByRole("button", { name: `Plan ${date}` }).click();
  await expect(page.getByRole("heading", { name: `Plan ${date}` })).toBeVisible();
  await expect(page.getByLabel("Season")).toBeVisible();
}

test("owner plans and removes template direct and rest entries across Today and Week", async ({
  page,
}, testInfo) => {
  await signIn(page);
  expect(await page.evaluate(() => Intl.DateTimeFormat().resolvedOptions().timeZone)).toBe(
    "America/Los_Angeles",
  );
  await provisionSchedulePrerequisites(page);
  await page.goto("/");
  await expect(page).toHaveURL(/\/today$/);
  await expect(page.getByRole("heading", { name: "Today" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Today" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Week", exact: true })).toBeVisible();
  await expect(page.getByText("Start cycling")).toBeVisible();
  await expectNoHorizontalOverflow(page);

  await page.getByRole("link", { name: "Week", exact: true }).click();
  await expect(page).toHaveURL(/\/week$/);
  const weekResponse = await page.request.get("/api/v1/week");
  expect(weekResponse.status()).toBe(200);
  const week = (await weekResponse.json()) as { days: Array<{ date: string }> };
  expect(week.days).toHaveLength(7);
  const [firstDate, restDate, emptyDate] = week.days.map((day) => day.date);
  for (const day of week.days) {
    await expect(page.getByText(day.date, { exact: true })).toBeVisible();
  }
  await expectNoHorizontalOverflow(page);

  await page.evaluate(() => {
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
  });
  for (let index = 0; index < 11; index += 1) await page.keyboard.press("Tab");
  await expectVisibleFocus(page.getByRole("button", { name: `Plan ${firstDate}` }));

  await openPlanner(page, firstDate);
  await page.getByLabel("Workout template").selectOption({ label: "Strength A" });
  await page.getByRole("button", { name: "Add to schedule" }).click();
  const strengthRow = page.getByText("Strength A", { exact: true }).locator("..");
  await expect(strengthRow).toContainText("50 min");
  await expect(strengthRow).toContainText("Squat");
  await expect(strengthRow).toContainText("Set 1: 5 reps · 100.500 lb · per hand");
  await expect(strengthRow).toContainText("Set 2: 8 reps · 80.250 kg · total");
  await expect(strengthRow).toContainText("W6 prior");

  await openPlanner(page, firstDate);
  await page.getByLabel("Workout template").selectOption({ label: "Easy ride" });
  await page.getByRole("button", { name: "Add to schedule" }).click();
  const templateRow = page.getByText("Easy ride", { exact: true }).locator("..");
  await expect(templateRow).toContainText("45 min · 12.250 mi");
  await expect(templateRow).toContainText("W6 prior");

  await openPlanner(page, firstDate);
  await page.getByLabel("Enter a workout directly").check();
  await page.getByLabel("Workout name").fill("W6 direct ride");
  await page.getByLabel("Activity type").selectOption("ride");
  await page.getByLabel("Duration in minutes (optional)").fill("30");
  await page.getByLabel("Distance (optional)").fill("8.750");
  await page.getByLabel("Distance unit").selectOption("mi");
  await page.getByRole("button", { name: "Add to schedule" }).click();
  const directRow = page.getByText("W6 direct ride", { exact: true }).locator("..");
  await expect(directRow).toContainText("30 min · 8.750 mi");

  await openPlanner(page, restDate);
  await page.getByLabel("Mark planned rest").check();
  await page.getByRole("button", { name: "Mark planned rest" }).click();
  await expect(page.getByText("Planned rest", { exact: true })).toBeVisible();
  await expect(
    page.getByText(emptyDate, { exact: true }).locator("..").locator(".."),
  ).toContainText("Open");
  await expectNoHorizontalOverflow(page);

  await openPlanner(page, restDate);
  await page.getByLabel("Enter a workout directly").check();
  await page.getByLabel("Workout name").fill("Blocked ride");
  await page.getByLabel("Activity type").selectOption("ride");
  await page.getByLabel("Distance (optional)").fill("3.125");
  await page.getByRole("button", { name: "Add to schedule" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "remove planned rest before scheduling a workout",
  );
  await expect(page.getByLabel("Workout name")).toHaveValue("Blocked ride");
  await expect(page.getByLabel("Distance (optional)")).toHaveValue("3.125");
  await expectNoHorizontalOverflow(page);
  if (process.env.KOACH_SCREENSHOT_DIR) {
    await page.screenshot({
      path: `${process.env.KOACH_SCREENSHOT_DIR}/koach-w6-week-conflict-${testInfo.project.name}.png`,
      fullPage: true,
    });
  }
  await page.getByRole("button", { name: "Cancel planning" }).click();

  await page.getByRole("button", { name: `Remove planned rest ${restDate}` }).click();
  await expect(page.getByText(restDate, { exact: true }).locator("..").locator("..")).toContainText(
    "Open",
  );
  await openPlanner(page, restDate);
  await page.getByLabel("Mark planned rest").check();
  await page.getByRole("button", { name: "Mark planned rest" }).click();
  await page.getByRole("button", { name: `Remove W6 direct ride ${firstDate}` }).click();
  await expect(page.getByText("W6 direct ride", { exact: true })).toHaveCount(0);
  await page.reload();
  await expect(page.getByText("Strength A", { exact: true })).toBeVisible();
  await expect(page.getByText("Easy ride", { exact: true })).toBeVisible();
  await expect(page.getByText("Planned rest", { exact: true })).toBeVisible();
  await expectNoHorizontalOverflow(page);

  await page.getByRole("link", { name: "Seasons" }).click();
  await page.getByLabel("Season name").fill("2026 W6 focus");
  await page.getByLabel("Start date").fill(firstDate);
  await page.getByLabel("End date (optional)").fill("");
  await page.getByRole("button", { name: "Create season" }).click();
  await page.getByRole("link", { name: "2026 W6 focus" }).click();
  await page.getByLabel("Goal", { exact: true }).fill("Sleep consistently");
  await page.getByLabel("Strategy (optional)").fill("Protect a steady bedtime.");
  await page.getByRole("button", { name: "Add goal" }).click();
  await page.getByRole("button", { name: "Make current" }).click();

  await page.getByRole("link", { name: "Today" }).click();
  await expect(page.getByRole("heading", { name: "Today" })).toBeVisible();
  await expect(page.getByText("Sleep consistently")).toBeVisible();
  await expect(page.getByText("Protect a steady bedtime.")).toBeVisible();
  const todayStrength = page.getByText("Strength A", { exact: true }).locator("..").locator("..");
  await expect(todayStrength).toContainText("100.500 lb · per hand");
  await expect(todayStrength).toContainText("W6 prior");
  await expect(
    page.getByText("Easy ride", { exact: true }).locator("..").locator(".."),
  ).toContainText("W6 prior");
  await page.reload();
  await expect(page.getByText("Strength A", { exact: true })).toBeVisible();
  await expect(page.getByText("Easy ride", { exact: true })).toBeVisible();
  await expect(page.getByText("Sleep consistently")).toBeVisible();
  await expectNoHorizontalOverflow(page);
  if (process.env.KOACH_SCREENSHOT_DIR) {
    await page.screenshot({
      path: `${process.env.KOACH_SCREENSHOT_DIR}/koach-w6-today-${testInfo.project.name}.png`,
      fullPage: true,
    });
  }

  await page.getByLabel("Koach home").click();
  await expect(page).toHaveURL(/\/today$/);
  await page.getByRole("link", { name: "Week", exact: true }).click();
  await expect(page.getByText("Strength A", { exact: true })).toBeVisible();
  await expect(page.getByText("Easy ride", { exact: true })).toBeVisible();
  await expect(page.getByText("Planned rest", { exact: true })).toBeVisible();
  await expect(
    page.getByText(emptyDate, { exact: true }).locator("..").locator(".."),
  ).toContainText("Open");
  await expectNoHorizontalOverflow(page);
  if (process.env.KOACH_SCREENSHOT_DIR) {
    await page.screenshot({
      path: `${process.env.KOACH_SCREENSHOT_DIR}/koach-w6-week-${testInfo.project.name}.png`,
      fullPage: true,
    });
  }
});
