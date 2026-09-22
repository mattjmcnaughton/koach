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

async function createPlan(
  page: Page,
  seasonId: string,
  plannedOn: string,
  name: string,
): Promise<string> {
  const response = await sameOriginPost(page, "/api/v1/schedule/workouts", {
    data: {
      season_id: seasonId,
      planned_on: plannedOn,
      name,
      activity_type: "strength",
      prescription: {
        schema_version: 1,
        duration_minutes: 45,
        exercises: [
          {
            name: "Back squat",
            sets: [{ reps: 5, load: { value: "100.500", unit: "lb", basis: "per_hand" } }],
          },
        ],
      },
    },
  });
  expect(response.status()).toBe(201);
  return ((await response.json()) as { id: string }).id;
}

async function recordStrength(
  page: Page,
  planId: string,
  sessionId: string,
  performedOn: string,
  outcome: "completed" | "partial",
  performance: object | null,
  note: string,
): Promise<void> {
  const response = await sameOriginPost(page, `/api/v1/schedule/workouts/${planId}/record`, {
    data: {
      outcome,
      session_id: sessionId,
      performed_on: performedOn,
      performance,
      note,
    },
  });
  expect(response.status()).toBe(200);
}

function plannedRecord(page: Page, name: string): Locator {
  return page
    .getByText(name, { exact: true })
    .first()
    .locator("xpath=ancestor::li[contains(@class, 'history-record')][1]");
}

function unplannedRecord(page: Page, name: string): Locator {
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

async function expectNoElementOverflow(element: Locator): Promise<void> {
  const widths = await element.evaluate((node) => ({
    client: node.clientWidth,
    scroll: node.scrollWidth,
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

test("owner reviews history and safely corrects training", async ({ page }, testInfo) => {
  await signIn(page);
  expect(await page.evaluate(() => Intl.DateTimeFormat().resolvedOptions().timeZone)).toBe(
    "America/Los_Angeles",
  );

  const previousResponse = await sameOriginPost(page, "/api/v1/seasons", {
    data: { name: "W9 previous", starts_on: "2025-01-01", ends_on: "2025-12-31" },
  });
  const currentResponse = await sameOriginPost(page, "/api/v1/seasons", {
    data: { name: "W9 current", starts_on: "2026-01-01", ends_on: null },
  });
  expect(previousResponse.status()).toBe(201);
  expect(currentResponse.status()).toBe(201);
  const previousId = ((await previousResponse.json()) as { id: string }).id;
  const currentId = ((await currentResponse.json()) as { id: string }).id;
  expect((await sameOriginPost(page, `/api/v1/seasons/${currentId}/select-current`)).status()).toBe(
    200,
  );

  const correctionPlanId = await createPlan(page, currentId, "2026-09-17", "W9 correction target");
  const correctionSessionId = crypto.randomUUID();
  await recordStrength(
    page,
    correctionPlanId,
    correctionSessionId,
    "2026-09-21",
    "partial",
    {
      schema_version: 1,
      exercises: [
        {
          name: "Front squat",
          sets: [{ reps: 4, load: { value: "70.500", unit: "kg", basis: "total" } }],
        },
      ],
    },
    "Original actual note",
  );

  const replacementPlanId = await createPlan(
    page,
    currentId,
    "2026-09-16",
    "W9 replacement target",
  );
  const replacementSessionId = crypto.randomUUID();
  expect(
    (
      await sameOriginPost(page, `/api/v1/schedule/workouts/${replacementPlanId}/record`, {
        data: {
          outcome: "replaced",
          session_id: replacementSessionId,
          performed_on: "2026-09-23",
          actual_name: "W9 replacement ride",
          actual_activity_type: "ride",
          performance: {
            schema_version: 1,
            distance: { value: "9.750", unit: "mi" },
          },
          note: "Replacement actual",
        },
      })
    ).status(),
  ).toBe(200);

  const discardPlanId = await createPlan(page, currentId, "2026-09-18", "W9 discard target");
  const discardSessionId = crypto.randomUUID();
  await recordStrength(
    page,
    discardPlanId,
    discardSessionId,
    "2026-09-20",
    "completed",
    null,
    "Saved before discard",
  );

  const skippedPlanId = await createPlan(page, currentId, "2026-09-19", "W9 recovery target");
  expect(
    (
      await sameOriginPost(page, `/api/v1/schedule/workouts/${skippedPlanId}/record`, {
        data: { outcome: "skipped", reason: "Recovery day" },
      })
    ).status(),
  ).toBe(200);

  const unplannedSessionId = crypto.randomUUID();
  expect(
    (
      await sameOriginPost(page, "/api/v1/training/sessions", {
        data: {
          session_id: unplannedSessionId,
          season_id: currentId,
          performed_on: "2026-09-22",
          name: "W9 history ride",
          activity_type: "ride",
          performance: {
            schema_version: 1,
            duration_minutes: 35,
            distance: { value: "7.500", unit: "mi" },
          },
          note: "Before correction",
        },
      })
    ).status(),
  ).toBe(201);

  const previousSessionId = crypto.randomUUID();
  expect(
    (
      await sameOriginPost(page, "/api/v1/training/sessions", {
        data: {
          session_id: previousSessionId,
          season_id: previousId,
          performed_on: "2025-03-14",
          name: "W9 previous ride",
          activity_type: "ride",
          performance: {
            schema_version: 1,
            distance: { value: "12.750", unit: "mi" },
          },
          note: null,
        },
      })
    ).status(),
  ).toBe(201);

  await page.goto("/history");
  await expect(page.getByRole("heading", { name: "Training history" })).toBeVisible();
  const records = page.locator("ol.history-list > li");
  await expect(records).toHaveCount(6);
  await expect(records.nth(0)).toContainText("W9 replacement target");
  await expect(records.nth(1)).toContainText("W9 history ride");
  await expect(records.nth(2)).toContainText("W9 correction target");
  await expect(records.nth(3)).toContainText("W9 discard target");
  await expect(records.nth(4)).toContainText("W9 recovery target");
  await expect(records.nth(5)).toContainText("W9 previous ride");
  for (const name of [
    "W9 replacement target",
    "W9 history ride",
    "W9 correction target",
    "W9 discard target",
    "W9 recovery target",
    "W9 previous ride",
  ]) {
    await expect(page.getByText(name, { exact: true })).toHaveCount(1);
  }

  const correction = plannedRecord(page, "W9 correction target");
  await expect(correction).toContainText("Original target");
  await expect(correction).toContainText("Planned 2026-09-17");
  await expect(correction).toContainText("Performed 2026-09-21");
  await expect(correction).toContainText("100.500 lb · per hand");
  await expect(correction).toContainText("70.500 kg · total");
  const replacement = plannedRecord(page, "W9 replacement target");
  await expect(replacement).toContainText("Original target");
  await expect(replacement).toContainText("Replaced");
  await expect(replacement).toContainText("W9 replacement ride · ride");
  await expect(replacement).toContainText("9.750 mi");
  await expect(plannedRecord(page, "W9 discard target")).toContainText(
    "Detailed measurements not recorded",
  );
  await expectNoHorizontalOverflow(page);

  await page.goto(`/seasons/${previousId}`);
  await expect(page.getByRole("heading", { name: "W9 previous" })).toBeVisible();
  await expect(page.locator("ol.history-list > li")).toHaveCount(1);
  await expect(page.getByText("W9 previous ride", { exact: true })).toBeVisible();
  await expect(page.getByText("W9 history ride", { exact: true })).toHaveCount(0);
  await page.getByRole("link", { name: "History", exact: true }).click();

  const correctionBodies: string[] = [];
  await page.route(`**/api/v1/schedule/workouts/${correctionPlanId}/record`, async (route) => {
    correctionBodies.push(route.request().postData() ?? "");
    if (correctionBodies.length === 1) {
      await route.fulfill({
        status: 503,
        contentType: "application/json",
        body: JSON.stringify({ detail: "controlled correction failure" }),
      });
      return;
    }
    await route.continue();
  });

  const correctionRecord = plannedRecord(page, "W9 correction target");
  await correctionRecord.getByRole("button", { name: "Edit W9 correction target" }).click();
  await correctionRecord.getByLabel("Note (optional)").fill("Unsaved correction");
  await correctionRecord.getByRole("button", { name: "Cancel correction" }).click();
  expect(correctionBodies).toHaveLength(0);
  await expect(correctionRecord).toContainText("Original actual note");

  await correctionRecord.getByRole("button", { name: "Edit W9 correction target" }).click();
  await correctionRecord.getByLabel("Actual exercise 1 set 1 load").fill("72.750");
  await correctionRecord.getByLabel("Note (optional)").fill("  Corrected actual note  ");
  await expectNoElementOverflow(correctionRecord.locator("form"));
  await expectVisibleKeyboardFocus(
    correctionRecord.getByRole("button", { name: "Save correction" }),
  );
  await correctionRecord.getByRole("button", { name: "Save correction" }).click();
  await expect(correctionRecord.getByRole("alert")).toContainText("controlled correction failure");
  await expect(correctionRecord.getByLabel("Actual exercise 1 set 1 load")).toHaveValue("72.750");
  await expect(correctionRecord.getByLabel("Note (optional)")).toHaveValue(
    "  Corrected actual note  ",
  );
  const unchangedHistory = (await (await page.request.get("/api/v1/history")).json()) as {
    entries: Array<{
      kind: string;
      workout?: { id: string; actual_session: { id: string; note: string } | null };
    }>;
  };
  const unchanged = unchangedHistory.entries.find(
    (entry) => entry.kind === "planned" && entry.workout?.id === correctionPlanId,
  )?.workout?.actual_session;
  expect(unchanged?.id).toBe(correctionSessionId);
  expect(unchanged?.note).toBe("Original actual note");
  await correctionRecord.getByRole("button", { name: "Save correction" }).click();
  await expect(correctionRecord).toContainText("72.750 kg · total");
  await expect(correctionRecord).toContainText("Corrected actual note");
  expect(correctionBodies).toHaveLength(2);
  expect(correctionBodies[1]).toBe(correctionBodies[0]);

  const correctedHistory = (await (await page.request.get("/api/v1/history")).json()) as {
    entries: Array<{
      kind: string;
      workout?: {
        id: string;
        actual_session: {
          id: string;
          performance: { exercises: Array<{ sets: Array<{ load: { value: string } }> }> };
        } | null;
      };
    }>;
  };
  const corrected = correctedHistory.entries.find(
    (entry) => entry.kind === "planned" && entry.workout?.id === correctionPlanId,
  )?.workout?.actual_session;
  expect(corrected?.id).toBe(correctionSessionId);
  expect(corrected?.performance.exercises[0].sets[0].load.value).toBe("72.750");

  let unplannedRequests = 0;
  await page.route(`**/api/v1/training/sessions/${unplannedSessionId}`, async (route) => {
    unplannedRequests += 1;
    await route.continue();
  });
  const historyBeforeCancel = (await (await page.request.get("/api/v1/history")).json()) as {
    entries: Array<{ kind: string; session?: object & { id: string } }>;
  };
  const unplannedBeforeCancel = historyBeforeCancel.entries.find(
    (entry) => entry.kind === "unplanned" && entry.session?.id === unplannedSessionId,
  )?.session;
  expect(unplannedBeforeCancel).toBeDefined();

  let ride = unplannedRecord(page, "W9 history ride");
  await ride.getByRole("button", { name: "Edit W9 history ride" }).click();
  await ride.getByLabel("Performed date").fill("2026-09-17");
  await ride.getByLabel("Activity name").fill("Unsaved ride");
  await ride.getByLabel("Actual distance").fill("99.999");
  await ride.getByLabel("Note (optional)").fill("Unsaved note");
  await ride.getByRole("button", { name: "Cancel correction" }).click();
  expect(unplannedRequests).toBe(0);
  await expect(ride).toContainText("W9 history ride");
  await expect(ride).toContainText("7.500 mi");
  const historyAfterCancel = (await (await page.request.get("/api/v1/history")).json()) as {
    entries: Array<{ kind: string; session?: object & { id: string } }>;
  };
  expect(
    historyAfterCancel.entries.find(
      (entry) => entry.kind === "unplanned" && entry.session?.id === unplannedSessionId,
    )?.session,
  ).toEqual(unplannedBeforeCancel);
  await page.reload();
  await expect(unplannedRecord(page, "W9 history ride")).toContainText("7.500 mi");

  ride = unplannedRecord(page, "W9 history ride");
  await ride.getByRole("button", { name: "Edit W9 history ride" }).click();
  await ride.getByLabel("Performed date").fill("2026-09-18");
  await ride.getByLabel("Activity name").fill("W9 corrected ride");
  await ride.getByLabel("Actual distance").fill("8.250");
  await ride.getByLabel("Note (optional)").fill("Corrected in place");
  await expectNoElementOverflow(ride.locator("form"));
  await expectNoHorizontalOverflow(page);
  await ride.getByRole("button", { name: "Save correction" }).click();
  expect(unplannedRequests).toBe(1);
  await expect(page.getByText("W9 corrected ride", { exact: true })).toBeVisible();
  await page.reload();
  ride = unplannedRecord(page, "W9 corrected ride");
  await expect(ride).toContainText("Performed 2026-09-18");
  await expect(ride).toContainText("8.250 mi");
  const correctedRideHistory = (await (await page.request.get("/api/v1/history")).json()) as {
    entries: Array<{
      kind: string;
      session?: { id: string; season_id: string; name: string };
    }>;
  };
  const correctedRide = correctedRideHistory.entries.find(
    (entry) => entry.kind === "unplanned" && entry.session?.name === "W9 corrected ride",
  )?.session;
  expect(correctedRide?.id).toBe(unplannedSessionId);
  expect(correctedRide?.season_id).toBe(currentId);

  let discardRequests = 0;
  await page.route(`**/api/v1/schedule/workouts/${discardPlanId}/record`, async (route) => {
    discardRequests += 1;
    await route.continue();
  });
  const discard = plannedRecord(page, "W9 discard target");
  await discard.getByRole("button", { name: "Edit W9 discard target" }).click();
  await discard.getByRole("radio", { name: "Skipped", exact: true }).check();
  await discard.getByRole("button", { name: "Save correction" }).click();
  await expect(discard.getByRole("alert")).toContainText("Confirm discarding");
  expect(discardRequests).toBe(0);
  await discard.getByLabel("Confirm discarding existing actual details").check();
  await discard.getByRole("button", { name: "Cancel correction" }).click();
  expect(discardRequests).toBe(0);
  await expect(discard).toContainText("Recorded actual");

  await discard.getByRole("button", { name: "Edit W9 discard target" }).click();
  await discard.getByRole("radio", { name: "Skipped", exact: true }).check();
  await discard.getByLabel("Reason (optional)").fill("Corrected to recovery");
  await discard.getByLabel("Confirm discarding existing actual details").check();
  await discard.getByRole("button", { name: "Save correction" }).click();
  await expect(discard).toContainText("Reported outcome");
  await expect(discard).toContainText("Corrected to recovery");
  expect(discardRequests).toBe(1);
  const finalHistoryResponse = await page.request.get("/api/v1/history");
  expect(finalHistoryResponse.status()).toBe(200);
  const finalEntries = (
    (await finalHistoryResponse.json()) as {
      entries: Array<{
        kind: string;
        workout?: { id: string; outcome: string; actual_session: object | null };
      }>;
    }
  ).entries;
  const discarded = finalEntries.find(
    (entry) => entry.kind === "planned" && entry.workout?.id === discardPlanId,
  )?.workout;
  expect(discarded?.outcome).toBe("skipped");
  expect(discarded?.actual_session).toBeNull();
  expect(finalEntries).toHaveLength(6);
  await expectNoHorizontalOverflow(page);

  if (process.env.KOACH_SCREENSHOT_DIR) {
    await page.screenshot({
      path: `${process.env.KOACH_SCREENSHOT_DIR}/koach-w9-history-${testInfo.project.name}.png`,
      fullPage: true,
    });
  }
});
