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

function addDay(iso: string): string {
  const date = new Date(`${iso}T12:00:00Z`);
  date.setUTCDate(date.getUTCDate() + 1);
  return date.toISOString().slice(0, 10);
}

function todayPlan(page: Page, name: string): Locator {
  return page.getByText(name, { exact: true }).first().locator("xpath=ancestor::li[1]");
}

function weekDay(page: Page, date: string): Locator {
  return page.getByText(date, { exact: true }).first().locator("xpath=ancestor::li[1]");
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

test("owner records detailed and unplanned training with safe retries", async ({
  page,
}, testInfo) => {
  await signIn(page);
  expect(await page.evaluate(() => Intl.DateTimeFormat().resolvedOptions().timeZone)).toBe(
    "America/Los_Angeles",
  );
  const today = await page.request.get("/api/v1/today");
  expect(today.status()).toBe(200);
  const localDate = ((await today.json()) as { local_date: string }).local_date;
  const restDate = addDay(localDate);
  const currentResponse = await sameOriginPost(page, "/api/v1/seasons", {
    data: { name: "W8 current", starts_on: "2026-01-01", ends_on: null },
  });
  const previousResponse = await sameOriginPost(page, "/api/v1/seasons", {
    data: { name: "W8 previous", starts_on: "2025-01-01", ends_on: "2025-12-31" },
  });
  expect(currentResponse.status()).toBe(201);
  expect(previousResponse.status()).toBe(201);
  const currentId = ((await currentResponse.json()) as { id: string }).id;
  const previousId = ((await previousResponse.json()) as { id: string }).id;
  expect((await sameOriginPost(page, `/api/v1/seasons/${currentId}/select-current`)).status()).toBe(
    200,
  );
  const planResponse = await sameOriginPost(page, "/api/v1/schedule/workouts", {
    data: {
      season_id: currentId,
      planned_on: localDate,
      name: "W8 strength target",
      activity_type: "strength",
      prescription: {
        schema_version: 1,
        duration_minutes: 50,
        exercises: [
          {
            name: "Back squat",
            sets: [
              {
                reps: 5,
                load: { value: "100.500", unit: "lb", basis: "per_hand" },
              },
            ],
          },
        ],
      },
    },
  });
  expect(planResponse.status()).toBe(201);
  expect(
    (
      await sameOriginPost(page, "/api/v1/schedule/rest", {
        data: { season_id: currentId, planned_on: restDate },
      })
    ).status(),
  ).toBe(201);

  let withheld = false;
  const unplannedBodies: string[] = [];
  await page.route("**/api/v1/training/sessions", async (route) => {
    const body = route.request().postData() ?? "";
    const parsed = JSON.parse(body) as { name: string };
    if (parsed.name === "Morning ride") {
      unplannedBodies.push(body);
      if (!withheld) {
        withheld = true;
        const committed = await route.fetch();
        expect(committed.status()).toBe(201);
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
  const strength = todayPlan(page, "W8 strength target");
  await expect(strength).toContainText("Back squat");
  await expect(strength).toContainText("100.500 lb · per hand");
  await strength.getByRole("button", { name: "Record W8 strength target" }).click();
  await strength.getByRole("radio", { name: "Partly completed" }).check();
  await strength.getByRole("button", { name: "Add actual exercise" }).click();
  await strength.getByLabel("Actual exercise 1 name").fill("Carry");
  await strength.getByRole("button", { name: "Save record" }).click();
  await expect(strength.getByRole("alert")).toContainText("needs reps or load");
  await expect(strength.getByLabel("Actual exercise 1 name")).toHaveValue("Carry");
  await strength.getByLabel("Actual exercise 1 set 1 reps").fill("12");
  await strength.getByLabel("Actual exercise 1 set 1 load").fill("80.250");
  await strength.getByLabel("Actual exercise 1 set 1 unit").selectOption("kg");
  await strength.getByLabel("Actual exercise 1 set 1 basis").selectOption("total");
  await expectVisibleKeyboardFocus(strength.getByRole("button", { name: "Save record" }));
  await strength.getByRole("button", { name: "Save record" }).click();
  await expect(strength.getByText("Recorded actual")).toBeVisible();
  await expect(strength).toContainText("Set 1: 12 reps · 80.250 kg · total");
  await expect(strength).toContainText("Set 1: 5 reps · 100.500 lb · per hand");

  const recordActivity = page.getByRole("button", { name: "Record unplanned activity" });
  await recordActivity.click();
  await page.getByLabel("Activity name").fill("Morning ride");
  await page.getByLabel("Activity type").selectOption("ride");
  await page.getByLabel("Actual duration in minutes").fill("25");
  await page.getByLabel("Actual distance").fill("6.500");
  await page.getByRole("button", { name: "Save activity" }).click();
  await expect(page.getByRole("alert")).toContainText("connection interrupted after save");
  await expect(page.getByLabel("Actual distance")).toHaveValue("6.500");
  await page.getByRole("button", { name: "Save activity" }).click();
  await expect(page.getByText("Morning ride", { exact: true })).toBeVisible();
  expect(unplannedBodies).toHaveLength(2);
  expect(unplannedBodies[1]).toBe(unplannedBodies[0]);

  await page.getByRole("button", { name: "Record unplanned activity" }).click();
  await page.getByLabel("Activity name").fill("Evening walk");
  await page.getByLabel("Activity type").selectOption("walk");
  await page.getByRole("button", { name: "Save activity" }).click();
  await expect(page.getByText("Evening walk", { exact: true })).toBeVisible();

  await page.getByRole("button", { name: "Record unplanned activity" }).click();
  await page.getByLabel("Season").selectOption(previousId);
  await page.getByLabel("Performed date").fill("2025-03-14");
  await page.getByLabel("Activity name").fill("Historical ride");
  await page.getByLabel("Activity type").selectOption("ride");
  await page.getByLabel("Actual distance").fill("12.750");
  await page.getByLabel("Distance unit").selectOption("mi");
  await page.getByRole("button", { name: "Save activity" }).click();
  await expect(page.getByRole("button", { name: "Record unplanned activity" })).toBeVisible();

  await page.getByRole("link", { name: "Week", exact: true }).click();
  const rest = weekDay(page, restDate);
  await expect(rest).toContainText("Planned rest");
  await rest.getByRole("button", { name: "Record unplanned activity" }).click();
  await rest.getByLabel("Activity name").fill("Rest day walk");
  await rest.getByLabel("Activity type").selectOption("walk");
  await rest.getByLabel("Actual distance").fill("2.250");
  await rest.getByRole("button", { name: "Save activity" }).click();
  await expect(rest).toContainText("Rest day walk");
  await expect(rest).toContainText("Planned rest");
  await expectNoHorizontalOverflow(page);

  const savedCurrent = await page.request.get(`/api/v1/week?starts_on=${localDate}`);
  const currentDays = (await savedCurrent.json()) as {
    days: Array<{ date: string; unplanned_sessions: Array<{ name: string }> }>;
  };
  expect(
    currentDays.days
      .find((day) => day.date === localDate)
      ?.unplanned_sessions.map((session) => session.name),
  ).toEqual(["Morning ride", "Evening walk"]);
  expect(currentDays.days.find((day) => day.date === restDate)?.unplanned_sessions[0]?.name).toBe(
    "Rest day walk",
  );
  const historical = await page.request.get("/api/v1/week?starts_on=2025-03-14");
  const historicalSession = (
    (await historical.json()) as {
      days: Array<{
        unplanned_sessions: Array<{
          season_id: string;
          performance: { distance: { value: string; unit: string } };
        }>;
      }>;
    }
  ).days[0].unplanned_sessions[0];
  expect(historicalSession.season_id).toBe(previousId);
  expect(historicalSession.performance.distance).toEqual({ value: "12.750", unit: "mi" });

  if (process.env.KOACH_SCREENSHOT_DIR) {
    await page.screenshot({
      path: `${process.env.KOACH_SCREENSHOT_DIR}/koach-w8-week-${testInfo.project.name}.png`,
      fullPage: true,
    });
    await page.goto("/today");
    await expect(page.getByText("Morning ride", { exact: true })).toBeVisible();
    await page.screenshot({
      path: `${process.env.KOACH_SCREENSHOT_DIR}/koach-w8-today-${testInfo.project.name}.png`,
      fullPage: true,
    });
  }
});
