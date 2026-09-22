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

async function expectNoHorizontalOverflow(page: Page): Promise<void> {
  const widths = await page.evaluate(() => ({
    client: document.documentElement.clientWidth,
    scroll: document.documentElement.scrollWidth,
  }));
  expect(widths.scroll).toBeLessThanOrEqual(widths.client);
}

async function expectVisibleKeyboardFocus(control: Locator): Promise<void> {
  await control.focus();
  await control.press("ArrowLeft");
  await expect(control).toBeFocused();
  const outline = await control.evaluate((element) => {
    const style = getComputedStyle(element);
    return { style: style.outlineStyle, width: style.outlineWidth };
  });
  expect(outline.style).not.toBe("none");
  expect(outline.width).not.toBe("0px");
}

function todayPlan(page: Page, name: string): Locator {
  return page.getByText(name, { exact: true }).first().locator("xpath=ancestor::li[1]");
}

function weekPlan(page: Page, name: string): Locator {
  return page
    .getByText(name, { exact: true })
    .first()
    .locator("xpath=ancestor::div[contains(@class, 'schedule-row')][1]");
}

async function createPlan(
  page: Page,
  seasonId: string,
  plannedOn: string,
  name: string,
  activityType: "strength" | "ride" | "run",
): Promise<string> {
  const prescription =
    activityType === "strength"
      ? {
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
              ],
            },
          ],
        }
      : {
          schema_version: 1,
          duration_minutes: 45,
          distance: { value: "12.250", unit: "mi" },
        };
  const response = await sameOriginPost(page, "/api/v1/schedule/workouts", {
    data: {
      season_id: seasonId,
      planned_on: plannedOn,
      name,
      activity_type: activityType,
      prescription,
    },
  });
  expect(response.status()).toBe(201);
  return ((await response.json()) as { id: string }).id;
}

test("owner records all quick outcomes and safely retries a lost response", async ({
  page,
}, testInfo) => {
  await signIn(page);
  expect(await page.evaluate(() => Intl.DateTimeFormat().resolvedOptions().timeZone)).toBe(
    "America/Los_Angeles",
  );
  const todayResponse = await page.request.get("/api/v1/today");
  expect(todayResponse.status()).toBe(200);
  const plannedOn = ((await todayResponse.json()) as { local_date: string }).local_date;
  const seasonResponse = await sameOriginPost(page, "/api/v1/seasons", {
    data: { name: "W7 quick log", starts_on: "2026-01-01", ends_on: null },
  });
  expect(seasonResponse.status()).toBe(201);
  const seasonId = ((await seasonResponse.json()) as { id: string }).id;
  expect((await sameOriginPost(page, `/api/v1/seasons/${seasonId}/select-current`)).status()).toBe(
    200,
  );

  const completedId = await createPlan(page, seasonId, plannedOn, "W7 completed", "strength");
  const partialId = await createPlan(page, seasonId, plannedOn, "W7 partial", "ride");
  const skippedId = await createPlan(page, seasonId, plannedOn, "W7 skipped", "run");
  const replacedId = await createPlan(page, seasonId, plannedOn, "W7 replaced", "strength");
  const cancelId = await createPlan(page, seasonId, plannedOn, "W7 cancel", "ride");
  const requestBodies: string[] = [];
  const requestUrls: string[] = [];
  let withheld = false;
  await page.route("**/api/v1/schedule/workouts/*/record", async (route) => {
    requestUrls.push(route.request().url());
    if (route.request().url().includes(partialId)) {
      requestBodies.push(route.request().postData() ?? "");
      if (!withheld) {
        withheld = true;
        const committed = await route.fetch();
        expect(committed.status()).toBe(200);
        await route.fulfill({
          status: 503,
          contentType: "application/json",
          body: JSON.stringify({ detail: "connection interrupted after save" }),
        });
        return;
      }
    }
    await route.continue();
  });

  await page.reload();
  await expect(page.getByRole("heading", { name: "Today" })).toBeVisible();
  await expectNoHorizontalOverflow(page);

  const completed = todayPlan(page, "W7 completed");
  await expect(completed).toContainText("Original target");
  await expect(completed).toContainText("50 min");
  await expect(completed).toContainText("Set 1: 5 reps · 100.500 lb · per hand");
  await completed.getByRole("button", { name: "Record W7 completed" }).click();
  await completed.getByRole("radio", { name: "Completed", exact: true }).check();
  await completed.getByLabel("Performed date").fill(plannedOn);
  await completed.getByLabel("Actual duration in minutes").fill("35");
  await completed.getByLabel("Note (optional)").fill("Finished smoothly.");
  await completed.getByRole("button", { name: "Save record" }).click();
  await expect(completed.getByText("Recorded actual")).toBeVisible();
  await expect(completed).toContainText("Completed");
  await expect(completed).toContainText("35 min");
  await expect(completed).toContainText("Detailed measurements not recorded");
  await expect(completed).toContainText(`Planned ${plannedOn} · Performed ${plannedOn}`);

  const partial = todayPlan(page, "W7 partial");
  await partial.getByRole("button", { name: "Record W7 partial" }).click();
  await partial.getByRole("radio", { name: "Partly completed", exact: true }).check();
  await partial.getByLabel("Actual duration in minutes").fill("20");
  await partial.getByLabel("Note (optional)").fill("  Windy but useful.  ");
  await partial.getByRole("button", { name: "Save record" }).click();
  await expect(partial.getByRole("alert")).toContainText("connection interrupted after save");
  await expect(partial.getByLabel("Actual duration in minutes")).toHaveValue("20");
  await expect(partial.getByLabel("Note (optional)")).toHaveValue("  Windy but useful.  ");
  if (process.env.KOACH_SCREENSHOT_DIR) {
    await page.screenshot({
      path: `${process.env.KOACH_SCREENSHOT_DIR}/koach-w7-retry-error-${testInfo.project.name}.png`,
      fullPage: true,
    });
  }
  await partial.getByRole("button", { name: "Save record" }).click();
  await expect(partial.getByText("Recorded actual")).toBeVisible();
  await expect(partial).toContainText("Windy but useful.");
  expect(requestBodies).toHaveLength(2);
  expect(requestBodies[1]).toBe(requestBodies[0]);

  const skipped = todayPlan(page, "W7 skipped");
  await skipped.getByRole("button", { name: "Record W7 skipped" }).click();
  await skipped.getByRole("radio", { name: "Skipped", exact: true }).check();
  await skipped.getByLabel("Reason (optional)").fill("Needed recovery.");
  await skipped.getByRole("button", { name: "Save record" }).click();
  await expect(skipped.getByText("Recorded actual")).toBeVisible();
  await expect(skipped).toContainText("No session");
  await expect(skipped).toContainText("Needed recovery.");

  const replaced = todayPlan(page, "W7 replaced");
  await replaced.getByRole("button", { name: "Record W7 replaced" }).click();
  await replaced.getByRole("radio", { name: "Replaced", exact: true }).check();
  await replaced.getByLabel("Actual workout name").fill("Lunch ride");
  await replaced.getByLabel("Actual activity type").selectOption("ride");
  await replaced.getByLabel("Actual duration in minutes").fill("25");
  await replaced.getByLabel("Note (optional)").fill("Rode outside instead.");
  await replaced.getByRole("button", { name: "Save record" }).click();
  await expect(replaced.getByText("Recorded actual")).toBeVisible();
  await expect(replaced).toContainText("Lunch ride · ride");
  await expect(replaced).toContainText("Squat");
  await expect(replaced).toContainText("100.500 lb · per hand");

  const cancel = todayPlan(page, "W7 cancel");
  await cancel.getByRole("button", { name: "Record W7 cancel" }).click();
  await cancel.getByRole("radio", { name: "Replaced", exact: true }).check();
  await cancel.getByLabel("Actual workout name").fill("Unsaved walk");
  await expectVisibleKeyboardFocus(cancel.getByRole("button", { name: "Cancel recording" }));
  await cancel.getByRole("button", { name: "Cancel recording" }).click();
  await expect(cancel.getByRole("button", { name: "Record W7 cancel" })).toBeVisible();
  expect(requestUrls.some((url) => url.includes(cancelId))).toBe(false);
  await expectNoHorizontalOverflow(page);

  await page.reload();
  await expect(todayPlan(page, "W7 completed").getByText("Recorded actual")).toBeVisible();
  await expect(todayPlan(page, "W7 partial")).toContainText("Windy but useful.");
  await expect(todayPlan(page, "W7 skipped")).toContainText("No session");
  await expect(todayPlan(page, "W7 replaced")).toContainText("Lunch ride · ride");
  await expect(
    todayPlan(page, "W7 cancel").getByRole("button", { name: "Record W7 cancel" }),
  ).toBeVisible();
  if (process.env.KOACH_SCREENSHOT_DIR) {
    await page.screenshot({
      path: `${process.env.KOACH_SCREENSHOT_DIR}/koach-w7-today-${testInfo.project.name}.png`,
      fullPage: true,
    });
  }

  await page.getByRole("link", { name: "Week", exact: true }).click();
  await expect(page).toHaveURL(/\/week$/);
  await expect(weekPlan(page, "W7 completed")).toContainText("Completed");
  await expect(weekPlan(page, "W7 partial")).toContainText("20 min");
  await expect(weekPlan(page, "W7 skipped")).toContainText("Needed recovery.");
  await expect(weekPlan(page, "W7 replaced")).toContainText("Lunch ride · ride");
  await expect(
    weekPlan(page, "W7 cancel").getByRole("button", { name: "Record W7 cancel" }),
  ).toBeVisible();
  await expectNoHorizontalOverflow(page);
  if (process.env.KOACH_SCREENSHOT_DIR) {
    await page.screenshot({
      path: `${process.env.KOACH_SCREENSHOT_DIR}/koach-w7-week-${testInfo.project.name}.png`,
      fullPage: true,
    });
  }

  const saved = await page.request.get(`/api/v1/week?starts_on=${plannedOn}`);
  expect(saved.status()).toBe(200);
  const savedPlans = (
    (await saved.json()) as {
      days: Array<{
        planned_workouts: Array<{
          id: string;
          outcome: string | null;
          actual_session: { id: string } | null;
        }>;
      }>;
    }
  ).days[0].planned_workouts;
  expect(savedPlans.find((plan) => plan.id === completedId)?.outcome).toBe("completed");
  expect(savedPlans.find((plan) => plan.id === partialId)?.outcome).toBe("partial");
  expect(savedPlans.find((plan) => plan.id === skippedId)?.actual_session).toBeNull();
  expect(savedPlans.find((plan) => plan.id === replacedId)?.outcome).toBe("replaced");
  expect(savedPlans.find((plan) => plan.id === cancelId)?.outcome).toBeNull();
});
